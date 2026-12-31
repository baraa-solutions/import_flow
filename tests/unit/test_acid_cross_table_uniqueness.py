"""
ACID-CROSS-TABLE (Scenario 6 live UAT bug):
Cross-table uniqueness enforcement between ``import_files.acid_number`` and active
``acid_registration_sessions.acid_number`` respecting split-shipment connected components.

Covers:
1. POST /api/v1/import-files (non-split) with ASCII, Arabic-Indic, Persian, and hyphenated ACID
   matching an active AcidRegistrationSession whose own ImportFile.acid_number is NULL -> 409 DOC_ACID_CONFLICT.
2. PUT /api/v1/import-files/{id} setting acid_number to an ACID owned by an unrelated active
   AcidRegistrationSession (even when owner ImportFile.acid_number is NULL) -> 409 DOC_ACID_CONFLICT.
3. Legacy unnormalized AcidRegistrationSession.acid_number (Arabic-Indic / Persian / hyphenated)
   still blocks non-split ImportFile create/update -> 409 DOC_ACID_CONFLICT.
4. Split child ImportFile linked to the SAME parent_import_file_id group as the session's
   ImportFile -> ALLOWED (create & update).
5. Soft-deleted (is_active=False) AcidRegistrationSession holding the ACID -> ALLOWED.
6. Orphan active AcidRegistrationSession (import_file_id=None) holding the ACID -> 409 DOC_ACID_CONFLICT.
7. Mirror direction (validate_no_duplicate_acid_number & HTTP endpoints):
   - POST /api/v1/import-documentation/acid-sessions (orphan import_file_id=None) with ACID already
     on an active ImportFile -> 409 DOC_ACID_CONFLICT.
   - PUT /api/v1/import-documentation/acid-sessions/{id} (orphan / detaching) setting ACID already
     on an active ImportFile -> 409 DOC_ACID_CONFLICT.
   - PATCH /api/v1/import-documentation/acid-sessions/{id}/restore whose ACID now lives on an
     unrelated active ImportFile (without an active session) -> 409 DOC_ACID_CONFLICT.
   - Direct validate_no_duplicate_acid_number with unrelated import_file_id -> 409 DOC_ACID_CONFLICT.
   - Allowed for the session's OWN import_file_id and for a split-shipment sibling/child!
8. Updating an ImportFile with its OWN linked session's ACID -> ALLOWED (no self-collision).
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.router import get_current_user as router_get_current_user
from modules.import_documentation.model import AcidRegistrationSession
from modules.import_documentation.validators import validate_no_duplicate_acid_number
from modules.import_files.model import ImportFile
from modules.users.model import User

ASCII_ACID = "1901234567890123456"
ARABIC_INDIC_ACID = "١٩٠١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦"
PERSIAN_ACID = "۱۹۰۱۲۳۴۵۶۷۸۹۰۱۲۳۴۵۶"
HYPHENATED_ACID = "19012-34567 89012-3456"
MASKED_ACID = "1901***3456"


@pytest.fixture
def env():
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Seed superuser for TestClient requests
    seed = SessionLocal()
    admin = User(
        username="uat_admin",
        email="uat_admin@example.com",
        hashed_password="x",
        full_name="UAT Admin",
        is_active=True,
        role="ADMIN",
    )
    seed.add(admin)
    seed.commit()
    seed.refresh(admin)
    admin_id = admin.user_id
    seed.close()

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    def _override_user():
        db = SessionLocal()
        try:
            return db.query(User).filter(User.user_id == admin_id).one()
        finally:
            db.close()

    saved_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = _override_get_db
    main.app.dependency_overrides[router_get_current_user] = _override_user

    client = TestClient(main.app)
    try:
        yield client, SessionLocal
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(saved_overrides)
        engine.dispose()


def _seed_import_file(
    db,
    code: str,
    *,
    acid_number: str | None = None,
    parent_id: int | None = None,
    is_active: bool = True,
) -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        custom_file_number=code,
        company_name="Delta Industrial",
        supplier_name="Shanghai Supplier",
        shipment_mode="Sea FCL",
        acid_number=acid_number,
        parent_import_file_id=parent_id,
        current_module="IMPORT_FILES",
        current_stage="STEP_01",
        progress_percent=0.0,
        next_action="Start",
        status="Open",
        is_active=is_active,
        created_by="tester",
        updated_by="tester",
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _seed_acid_session(
    db,
    acid_code: str,
    acid_number: str,
    *,
    import_file_id: int | None = None,
    is_active: bool = True,
) -> AcidRegistrationSession:
    today = date.today()
    sess = AcidRegistrationSession(
        acid_code=acid_code,
        acid_number=acid_number,
        import_file_id=import_file_id,
        importer_name="Delta Industrial",
        importer_tax_id="100-200-300",
        exporter_name="Shanghai Supplier",
        exporter_reg_id="EXP-CN-1",
        exporter_country="China",
        proforma_invoice_no="PI-UAT-1",
        pol_name="Shanghai",
        pod_name="Alexandria",
        requested_date=today - timedelta(days=5),
        generated_date=today - timedelta(days=2),
        expiry_date=today + timedelta(days=90),
        status="Verified",
        is_active=is_active,
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


def _import_file_payload(
    custom_num: str,
    acid_number: str | None = None,
    parent_id: int | None = None,
) -> dict:
    payload = {
        "custom_file_number": custom_num,
        "company_name": "Delta Industrial",
        "supplier_name": "Shanghai Supplier",
        "shipment_mode": "Sea FCL",
        "acid_number": acid_number,
        "initial_starting_step": "STEP_01",
    }
    if parent_id is not None:
        payload["parent_import_file_id"] = parent_id
    return payload


def _acid_session_payload(acid_number: str, import_file_id: int | None = None) -> dict:
    today = date.today()
    return {
        "import_file_id": import_file_id,
        "acid_number": acid_number,
        "importer_name": "Delta Industrial",
        "importer_tax_id": "100-200-300",
        "exporter_name": "Shanghai Supplier",
        "exporter_reg_id": "EXP-CN-1",
        "exporter_country": "China",
        "proforma_invoice_no": "PI-UAT-2",
        "pol_name": "Shanghai",
        "pod_name": "Alexandria",
        "requested_date": (today - timedelta(days=5)).isoformat(),
        "generated_date": (today - timedelta(days=2)).isoformat(),
        "expiry_date": (today + timedelta(days=90)).isoformat(),
    }


def _assert_masked_conflict(detail: dict, expected_code: str | None = None, *, expected_masked: str = MASKED_ACID) -> None:
    assert detail.get("code") == "DOC_ACID_CONFLICT"
    assert detail.get("acid_number") == expected_masked
    assert detail.get("current_acid_number") == expected_masked
    msg = detail.get("message", "")
    assert expected_masked in msg
    for raw_variant in (ASCII_ACID, ARABIC_INDIC_ACID, PERSIAN_ACID, HYPHENATED_ACID):
        assert raw_variant not in msg
    if expected_code is not None:
        assert detail.get("import_file_code") == expected_code


# ---------------------------------------------------------------------------
# 1. Forward direction: ImportFile create/update vs AcidRegistrationSession
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "incoming_acid",
    [ASCII_ACID, ARABIC_INDIC_ACID, PERSIAN_ACID, HYPHENATED_ACID],
)
def test_post_import_file_blocked_when_active_session_owns_acid_with_null_file_acid(
    env, incoming_acid
):
    client, SessionLocal = env
    db = SessionLocal()
    owner_file = _seed_import_file(db, "IMP-UAT-SPL-001", acid_number=None)
    _seed_acid_session(db, "ACID-UAT-001", ASCII_ACID, import_file_id=owner_file.import_file_id)
    db.close()

    resp = client.post(
        "/api/v1/import-files",
        json=_import_file_payload("IMP-UAT-DUP-001", acid_number=incoming_acid),
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="ACID-UAT-001")

    db = SessionLocal()
    assert db.query(ImportFile).filter_by(custom_file_number="IMP-UAT-DUP-001").first() is None
    db.close()


def test_put_import_file_blocked_when_unrelated_active_session_owns_acid(env):
    client, SessionLocal = env
    db = SessionLocal()
    owner_file = _seed_import_file(db, "IMP-UAT-OWN-001", acid_number=None)
    _seed_acid_session(db, "ACID-UAT-OWN-001", ASCII_ACID, import_file_id=owner_file.import_file_id)
    unrelated = _seed_import_file(db, "IMP-UAT-UNREL-001", acid_number=None)
    unrelated_id = unrelated.import_file_id
    unrelated_ver = unrelated.version
    db.close()

    resp = client.put(
        f"/api/v1/import-files/{unrelated_id}",
        json={"acid_number": ARABIC_INDIC_ACID, "version": unrelated_ver},
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="ACID-UAT-OWN-001")

    db = SessionLocal()
    refreshed = db.query(ImportFile).filter_by(import_file_id=unrelated_id).one()
    assert refreshed.acid_number is None
    db.close()


def test_legacy_unnormalized_active_session_blocks_import_file_create(env):
    client, SessionLocal = env
    db = SessionLocal()
    owner_file = _seed_import_file(db, "IMP-UAT-LEG-001", acid_number=None)
    _seed_acid_session(db, "ACID-UAT-LEG-001", ARABIC_INDIC_ACID, import_file_id=owner_file.import_file_id)
    db.close()

    resp = client.post(
        "/api/v1/import-files",
        json=_import_file_payload("IMP-UAT-LEG-002", acid_number=HYPHENATED_ACID),
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="ACID-UAT-LEG-001")


def test_split_child_in_same_parent_group_as_session_is_allowed(env):
    client, SessionLocal = env
    db = SessionLocal()
    parent = _seed_import_file(db, "IMP-UAT-PAR-001", acid_number=None)
    _seed_acid_session(db, "ACID-UAT-PAR-001", ASCII_ACID, import_file_id=parent.import_file_id)
    parent_id = parent.import_file_id
    db.close()

    # Creating a split child with the same ACID is allowed
    resp_child = client.post(
        "/api/v1/import-files",
        json=_import_file_payload("IMP-UAT-CHD-001", acid_number=ARABIC_INDIC_ACID, parent_id=parent_id),
    )
    assert resp_child.status_code == 201, resp_child.text
    assert resp_child.json()["acid_number"] == ASCII_ACID

    # Updating the owner file itself to carry its own session's ACID is also allowed
    db = SessionLocal()
    parent_refreshed = db.query(ImportFile).filter_by(import_file_id=parent_id).one()
    parent_ver = parent_refreshed.version
    db.close()

    resp_owner = client.put(
        f"/api/v1/import-files/{parent_id}",
        json={"acid_number": ASCII_ACID, "version": parent_ver},
    )
    assert resp_owner.status_code == 200, resp_owner.text
    assert resp_owner.json()["acid_number"] == ASCII_ACID


def test_soft_deleted_session_does_not_block_import_file_create(env):
    client, SessionLocal = env
    db = SessionLocal()
    owner_file = _seed_import_file(db, "IMP-UAT-DEL-001", acid_number=None)
    _seed_acid_session(
        db,
        "ACID-UAT-DEL-001",
        ASCII_ACID,
        import_file_id=owner_file.import_file_id,
        is_active=False,
    )
    db.close()

    resp = client.post(
        "/api/v1/import-files",
        json=_import_file_payload("IMP-UAT-NEW-001", acid_number=ASCII_ACID),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["acid_number"] == ASCII_ACID


def test_orphan_active_session_blocks_import_file_create_and_update(env):
    client, SessionLocal = env
    db = SessionLocal()
    _seed_acid_session(db, "ACID-UAT-ORPH-001", ASCII_ACID, import_file_id=None)
    existing = _seed_import_file(db, "IMP-UAT-ORPH-UPD", acid_number=None)
    existing_id = existing.import_file_id
    existing_ver = existing.version
    db.close()

    resp_create = client.post(
        "/api/v1/import-files",
        json=_import_file_payload("IMP-UAT-ORPH-CR", acid_number=ASCII_ACID),
    )
    assert resp_create.status_code == 409, resp_create.text
    _assert_masked_conflict(resp_create.json()["detail"], expected_code="ACID-UAT-ORPH-001")

    resp_upd = client.put(
        f"/api/v1/import-files/{existing_id}",
        json={"acid_number": PERSIAN_ACID, "version": existing_ver},
    )
    assert resp_upd.status_code == 409, resp_upd.text
    _assert_masked_conflict(resp_upd.json()["detail"], expected_code="ACID-UAT-ORPH-001")


# ---------------------------------------------------------------------------
# 2. Mirror direction: AcidRegistrationSession vs unrelated active ImportFile
# ---------------------------------------------------------------------------

def test_mirror_orphan_acid_session_create_blocked_by_active_import_file(env):
    client, SessionLocal = env
    db = SessionLocal()
    _seed_import_file(db, "IMP-MIR-OWN-001", acid_number=ASCII_ACID)
    db.close()

    resp = client.post(
        "/api/v1/import-documentation/acid-sessions",
        json=_acid_session_payload(ARABIC_INDIC_ACID, import_file_id=None),
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="IMP-MIR-OWN-001")

    db = SessionLocal()
    assert db.query(AcidRegistrationSession).count() == 0
    db.close()


def test_mirror_acid_session_create_allowed_on_same_file_and_split_group(env):
    client, SessionLocal = env
    db = SessionLocal()
    parent = _seed_import_file(db, "IMP-MIR-PAR-001", acid_number=ASCII_ACID)
    child = _seed_import_file(db, "IMP-MIR-CHD-001", acid_number=None, parent_id=parent.import_file_id)
    parent_id = parent.import_file_id
    child_id = child.import_file_id
    db.close()

    # Direct validator allows the owner file itself (before any active session exists for the ACID,
    # since uq_acid_sessions_active_number enforces at most one active AcidRegistrationSession row)
    db = SessionLocal()
    validate_no_duplicate_acid_number(db, ASCII_ACID, import_file_id=parent_id)
    db.close()

    # Allowed directly on a split child sharing parent's connected component
    resp_child = client.post(
        "/api/v1/import-documentation/acid-sessions",
        json=_acid_session_payload(ARABIC_INDIC_ACID, import_file_id=child_id),
    )
    assert resp_child.status_code == 201, resp_child.text
    assert resp_child.json()["acid_number"] == ASCII_ACID


def test_mirror_restore_acid_session_blocked_by_unrelated_active_import_file(env):
    client, SessionLocal = env
    db = SessionLocal()
    orig_file = _seed_import_file(db, "IMP-MIR-RST-001", acid_number=None)
    deleted = _seed_acid_session(
        db,
        "ACID-MIR-RST-001",
        ASCII_ACID,
        import_file_id=orig_file.import_file_id,
        is_active=False,
    )
    deleted_id = deleted.acid_id
    # An unrelated active ImportFile now holds the same ACID (with no session row)
    _seed_import_file(db, "IMP-MIR-RST-002", acid_number=ASCII_ACID)
    db.close()

    resp = client.patch(f"/api/v1/import-documentation/acid-sessions/{deleted_id}/restore")
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="IMP-MIR-RST-002")

    db = SessionLocal()
    assert db.query(AcidRegistrationSession).filter_by(acid_id=deleted_id).one().is_active is False
    db.close()


def test_mirror_validator_direct_unrelated_import_file_rejected(env):
    _, SessionLocal = env
    db = SessionLocal()
    _seed_import_file(db, "IMP-MIR-DIR-001", acid_number=ASCII_ACID)
    unrelated = _seed_import_file(db, "IMP-MIR-DIR-002", acid_number=None)

    with pytest.raises(HTTPException) as exc:
        validate_no_duplicate_acid_number(db, ARABIC_INDIC_ACID, import_file_id=unrelated.import_file_id)
    assert exc.value.status_code == 409
    _assert_masked_conflict(exc.value.detail, expected_code="IMP-MIR-DIR-001")
    db.close()


def test_put_acid_session_detach_null_bypass1_blocked(env):
    """
    Bypass #1: active session S1 linked to active ImportFile F1 holding ACID_A.
    Sending PUT {"import_file_id": null} must NOT detach S1 into an orphan holding ACID_A.
    """
    client, SessionLocal = env
    db = SessionLocal()
    f1 = _seed_import_file(db, "IMP-DET-001", acid_number=ASCII_ACID)
    s1 = _seed_acid_session(db, "ACID-DET-001", ASCII_ACID, import_file_id=f1.import_file_id)
    f1_id = f1.import_file_id
    s1_id = s1.acid_id
    s1_ver = s1.version
    db.close()

    resp = client.put(
        f"/api/v1/import-documentation/acid-sessions/{s1_id}",
        json={"import_file_id": None, "version": s1_ver},
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="IMP-DET-001")

    db = SessionLocal()
    refreshed = db.query(AcidRegistrationSession).filter_by(acid_id=s1_id).one()
    assert refreshed.import_file_id == f1_id
    db.close()


def test_put_acid_session_detach_null_with_sibling_acid_bypass2_blocked(env):
    """
    Bypass #2: active session S1 linked to F1 (in split group with F2 holding ACID_B).
    Sending PUT {"import_file_id": null, "acid_number": ACID_B} must return 409 DOC_ACID_CONFLICT.
    """
    acid_b = "9876543210987654321"
    acid_b_masked = "9876***4321"
    client, SessionLocal = env
    db = SessionLocal()
    f1 = _seed_import_file(db, "IMP-DET2-PAR", acid_number=None)
    _seed_import_file(db, "IMP-DET2-CHD", acid_number=acid_b, parent_id=f1.import_file_id)
    s1 = _seed_acid_session(db, "ACID-DET2-001", ASCII_ACID, import_file_id=f1.import_file_id)
    f1_id = f1.import_file_id
    s1_id = s1.acid_id
    s1_ver = s1.version
    db.close()

    resp = client.put(
        f"/api/v1/import-documentation/acid-sessions/{s1_id}",
        json={"import_file_id": None, "acid_number": acid_b, "version": s1_ver},
    )
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert detail.get("code") == "DOC_ACID_CONFLICT"
    assert detail.get("acid_number") == acid_b_masked
    assert detail.get("current_acid_number") == acid_b_masked
    assert acid_b not in detail.get("message", "")
    assert detail.get("import_file_code") == "IMP-DET2-CHD"

    db = SessionLocal()
    refreshed = db.query(AcidRegistrationSession).filter_by(acid_id=s1_id).one()
    assert refreshed.import_file_id == f1_id
    assert refreshed.acid_number == ASCII_ACID
    db.close()


@pytest.mark.parametrize("placeholder", ["PENDING", "REQUESTED", "DRAFT"])
def test_placeholders_allowed_cross_table_both_directions(env, placeholder):
    client, SessionLocal = env
    db = SessionLocal()
    owner_file = _seed_import_file(db, f"IMP-PH-{placeholder}-1", acid_number=placeholder)
    _seed_acid_session(db, f"ACID-PH-{placeholder}-1", placeholder, import_file_id=owner_file.import_file_id)
    db.close()

    # ImportFile create with same placeholder is allowed
    resp_file = client.post(
        "/api/v1/import-files",
        json=_import_file_payload(f"IMP-PH-{placeholder}-2", acid_number=placeholder),
    )
    assert resp_file.status_code == 201, resp_file.text

    # Orphan AcidRegistrationSession create with same placeholder is allowed
    resp_sess = client.post(
        "/api/v1/import-documentation/acid-sessions",
        json=_acid_session_payload(placeholder, import_file_id=None),
    )
    assert resp_sess.status_code == 201, resp_sess.text


def test_mirror_legacy_unnormalized_import_file_blocks_orphan_session(env):
    client, SessionLocal = env
    db = SessionLocal()
    # Legacy row stored unnormalized Arabic-Indic digits directly in import_files.acid_number
    _seed_import_file(db, "IMP-MIR-LEG-001", acid_number=ARABIC_INDIC_ACID)
    db.close()

    resp = client.post(
        "/api/v1/import-documentation/acid-sessions",
        json=_acid_session_payload(HYPHENATED_ACID, import_file_id=None),
    )
    assert resp.status_code == 409, resp.text
    _assert_masked_conflict(resp.json()["detail"], expected_code="IMP-MIR-LEG-001")


def test_session_to_session_legacy_unnormalized_blocked_and_masked(env):
    _, SessionLocal = env
    db = SessionLocal()
    _seed_acid_session(db, "ACID-LEG-S1", ARABIC_INDIC_ACID, import_file_id=None)

    with pytest.raises(HTTPException) as exc:
        validate_no_duplicate_acid_number(db, ASCII_ACID, import_file_id=None)
    assert exc.value.status_code == 409
    _assert_masked_conflict(exc.value.detail, expected_code="ACID-LEG-S1")
    db.close()
