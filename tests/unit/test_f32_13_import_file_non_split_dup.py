"""
F32:13 — Non-split ImportFile duplicate ACID prevention (code-level connected-component guard).

Covers every ImportFile.acid_number and parent_import_file_id write path:
1. create_import_file_service (ASCII, Arabic-Indic, Persian, hyphenated/spaced)
2. update_import_file_service (acid_number change + ASCII/Arabic-Indic/Persian/hyphenated variants)
3. update_import_file_service reparenting (direct child detach + bridge node A <- B <- C split + safe detach with acid_number=None)
4. clone_import_file_service (resets acid_number to None)
5. create_partial_batch_service (links parent_import_file_id, does not copy acid_number)
6. acid_session_service.create_acid_session_service (insert + upsert branches atomic rollback on conflict)
7. acid_session_service.update_acid_session_service (atomic rollback on conflict)
8. smart_document_upload.apply_extracted_invoice_service (normalized conflict rejection across unrelated files)
9. repo.create_import_file & repo.update_import_file (direct low-level normalization + guard)
10. Valid split-shipment sharing inside same connected component (parent<->child, child<->parent, sibling<->sibling, grandchild<->root)
11. Placeholders ('', 'PENDING', 'REQUESTED', 'DRAFT', None) always allowed concurrently
12. Soft-deleted ImportFiles ignored as conflicts and as graph bridges; restore-mode conflict check via validate_no_duplicate_import_file_acid(..., treat_current_as_active=True)
13. Legacy unnormalized DB rows (Arabic-Indic / Persian / hyphenated stored directly in DB) still detected and blocked
14. Error contract: HTTP 409 with code='DOC_ACID_CONFLICT' and masked ACID ('5281***0014')
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all ORM models on Base.metadata
from database.database import Base
from modules.common.acid_rules import mask_acid
from modules.import_documentation import acid_session_service
from modules.import_documentation.model import AcidRegistrationSession
from modules.import_documentation.schemas import AcidRegistrationCreate, AcidRegistrationUpdate
from modules.import_files import import_file_lifecycle_service as if_svc
from modules.import_files import repository as if_repo
from modules.import_files import validators as if_validators
from modules.import_files.model import ImportFile
from modules.import_files.schemas import (
    CloneImportFileRequest,
    CreatePartialBatchRequest,
    ImportFileCreate,
    ImportFileUpdate,
)
from modules.smart_document_upload.schemas import ApplyInvoiceRequest, InvoiceApplyData
from modules.smart_document_upload.service import apply_extracted_invoice_service

ASCII_ACID = "5281534391025810014"
ARABIC_INDIC_ACID = "٥٢٨١٥٣٤٣٩١٠٢٥٨١٠٠١٤"
PERSIAN_ACID = "۵۲۸۱۵۳۴۳۹۱۰۲۵۸۱۰۰۱۴"
HYPHENATED_ACID = "52815-34391 02581-0014"
MASKED_ACID = "5281***0014"

OTHER_ASCII_ACID = "1234567890123456789"
OTHER_ARABIC_ACID = "١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦٧٨٩"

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
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _create_file(
    db,
    custom_num: str,
    acid: str | None = None,
    parent_id: int | None = None,
) -> ImportFile:
    return if_svc.create_import_file_service(
        db,
        ImportFileCreate(
            custom_file_number=custom_num,
            company_name="Delta Industrial",
            supplier_name="Shanghai Supplier",
            shipment_mode="Sea FCL",
            acid_number=acid,
            parent_import_file_id=parent_id,
            initial_starting_step="STEP_01",
        ),
        current_user="tester",
    )


def _acid_create(import_file_id: int, acid_number: str, version: int | None = None) -> AcidRegistrationCreate:
    today = date.today()
    return AcidRegistrationCreate(
        import_file_id=import_file_id,
        acid_number=acid_number,
        requested_date=today - timedelta(days=5),
        generated_date=today - timedelta(days=2),
        expiry_date=today + timedelta(days=90),
        version=version,
        **ACID_COMMON,
    )


def _assert_doc_acid_conflict(exc: HTTPException, expected_masked: str = MASKED_ACID) -> None:
    assert exc.status_code == 409
    assert isinstance(exc.detail, dict)
    assert exc.detail.get("code") == "DOC_ACID_CONFLICT"
    assert exc.detail.get("acid_number") == expected_masked
    assert exc.detail.get("current_acid_number") == expected_masked
    assert expected_masked in exc.detail.get("message", "")
    assert ASCII_ACID not in exc.detail.get("message", "")


def test_mask_acid_convention():
    assert mask_acid(ASCII_ACID) == MASKED_ACID
    assert mask_acid(ARABIC_INDIC_ACID) == MASKED_ACID
    assert mask_acid(PERSIAN_ACID) == MASKED_ACID
    assert mask_acid(HYPHENATED_ACID) == MASKED_ACID
    assert mask_acid("12345678") == "***"
    assert mask_acid(None) == "***"


# ---------------------------------------------------------------------------
# 1. Create / Update paths reject all normalized variants on non-split files
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dup_acid", [ASCII_ACID, ARABIC_INDIC_ACID, PERSIAN_ACID, HYPHENATED_ACID])
def test_create_import_file_rejects_non_split_duplicate_acid(db_session, dup_acid):
    f1 = _create_file(db_session, "F-CR-1", acid=ASCII_ACID)
    assert f1.acid_number == ASCII_ACID

    with pytest.raises(HTTPException) as exc:
        _create_file(db_session, "F-CR-2", acid=dup_acid)
    _assert_doc_acid_conflict(exc.value)

    assert db_session.query(ImportFile).filter_by(custom_file_number="F-CR-2").first() is None


@pytest.mark.parametrize("dup_acid", [ASCII_ACID, ARABIC_INDIC_ACID, PERSIAN_ACID, HYPHENATED_ACID])
def test_update_import_file_rejects_non_split_duplicate_acid(db_session, dup_acid):
    _create_file(db_session, "F-UP-1", acid=ASCII_ACID)
    f2 = _create_file(db_session, "F-UP-2", acid=None)

    with pytest.raises(HTTPException) as exc:
        if_svc.update_import_file_service(
            db_session,
            f2.import_file_id,
            ImportFileUpdate(acid_number=dup_acid, version=f2.version),
            actor="tester",
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(f2)
    assert f2.acid_number is None


def test_legacy_unnormalized_existing_row_still_blocks_duplicate(db_session):
    f1 = _create_file(db_session, "F-LEG-1", acid=None)
    # Simulate a legacy row containing unnormalized Arabic-Indic digits written directly to DB
    f1.acid_number = ARABIC_INDIC_ACID
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        _create_file(db_session, "F-LEG-2", acid=HYPHENATED_ACID)
    _assert_doc_acid_conflict(exc.value)


# ---------------------------------------------------------------------------
# 2. Reparenting integrity (direct detach + bridge node + atomic clear)
# ---------------------------------------------------------------------------

def test_reparent_detach_child_with_shared_acid_rejected(db_session):
    parent = _create_file(db_session, "F-RP-P", acid=ASCII_ACID)
    child = _create_file(db_session, "F-RP-C", acid=ASCII_ACID, parent_id=parent.import_file_id)

    with pytest.raises(HTTPException) as exc:
        if_svc.update_import_file_service(
            db_session,
            child.import_file_id,
            ImportFileUpdate(parent_import_file_id=None, version=child.version),
            actor="tester",
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(child)
    assert child.parent_import_file_id == parent.import_file_id


def test_reparent_to_unrelated_parent_with_shared_acid_rejected(db_session):
    parent = _create_file(db_session, "F-RPU-P", acid=ASCII_ACID)
    child = _create_file(db_session, "F-RPU-C", acid=ASCII_ACID, parent_id=parent.import_file_id)
    other = _create_file(db_session, "F-RPU-O", acid=None)

    with pytest.raises(HTTPException) as exc:
        if_svc.update_import_file_service(
            db_session,
            child.import_file_id,
            ImportFileUpdate(parent_import_file_id=other.import_file_id, version=child.version),
            actor="tester",
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(child)
    assert child.parent_import_file_id == parent.import_file_id


def test_reparent_bridge_node_separating_root_and_grandchild_rejected(db_session):
    a = _create_file(db_session, "F-BR-A", acid=ASCII_ACID)
    b = _create_file(db_session, "F-BR-B", acid=None, parent_id=a.import_file_id)
    c = _create_file(db_session, "F-BR-C", acid=ARABIC_INDIC_ACID, parent_id=b.import_file_id)

    with pytest.raises(HTTPException) as exc:
        if_svc.update_import_file_service(
            db_session,
            b.import_file_id,
            ImportFileUpdate(parent_import_file_id=None, version=b.version),
            actor="tester",
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(b)
    assert b.parent_import_file_id == a.import_file_id
    assert c.parent_import_file_id == b.import_file_id


def test_reparent_detach_allowed_when_clearing_acid_in_same_update(db_session):
    parent = _create_file(db_session, "F-RPC-P", acid=ASCII_ACID)
    child = _create_file(db_session, "F-RPC-C", acid=ASCII_ACID, parent_id=parent.import_file_id)

    updated = if_svc.update_import_file_service(
        db_session,
        child.import_file_id,
        ImportFileUpdate(parent_import_file_id=None, acid_number=None, version=child.version),
        actor="tester",
    )
    assert updated.parent_import_file_id is None
    assert updated.acid_number is None


# ---------------------------------------------------------------------------
# 3. Clone & Partial Batch paths
# ---------------------------------------------------------------------------

def test_clone_resets_acid_and_partial_batch_shares_component(db_session):
    parent = _create_file(db_session, "F-CP-1", acid=ASCII_ACID)

    cloned = if_svc.clone_import_file_service(
        db_session,
        parent.import_file_id,
        CloneImportFileRequest(target_import_file_code="IMP-CLONE-F32", target_custom_file_number="F-CLONE-F32"),
        current_user="tester",
    )
    assert cloned.acid_number is None

    batch = if_svc.create_partial_batch_service(
        db_session,
        parent.import_file_id,
        CreatePartialBatchRequest(target_import_file_code="IMP-BATCH-F32", target_custom_file_number="F-BATCH-F32"),
        current_user="tester",
    )
    assert batch.parent_import_file_id == parent.import_file_id
    assert batch.acid_number is None

    # Assigning parent's ACID to the linked partial batch IS allowed
    updated_batch = if_svc.update_import_file_service(
        db_session,
        batch.import_file_id,
        ImportFileUpdate(acid_number=PERSIAN_ACID, version=batch.version),
        actor="tester",
    )
    assert updated_batch.acid_number == ASCII_ACID

    # Assigning parent's ACID to the unrelated cloned file MUST fail with 409 DOC_ACID_CONFLICT
    with pytest.raises(HTTPException) as exc:
        if_svc.update_import_file_service(
            db_session,
            cloned.import_file_id,
            ImportFileUpdate(acid_number=ARABIC_INDIC_ACID, version=cloned.version),
            actor="tester",
        )
    _assert_doc_acid_conflict(exc.value)


# ---------------------------------------------------------------------------
# 4. ACID session sync paths (create insert, create upsert, update)
# ---------------------------------------------------------------------------

def test_acid_session_create_insert_rejects_and_rolls_back_on_import_file_dup(db_session):
    _create_file(db_session, "F-AS1-1", acid=ASCII_ACID)
    f2 = _create_file(db_session, "F-AS1-2", acid=None)

    with pytest.raises(HTTPException) as exc:
        acid_session_service.create_acid_session_service(
            db_session, _acid_create(f2.import_file_id, ARABIC_INDIC_ACID), user="tester"
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(f2)
    assert f2.acid_number is None
    assert db_session.query(AcidRegistrationSession).filter_by(import_file_id=f2.import_file_id).first() is None


def test_acid_session_create_upsert_rejects_and_rolls_back_on_import_file_dup(db_session):
    _create_file(db_session, "F-AS2-1", acid=ASCII_ACID)
    f2 = _create_file(db_session, "F-AS2-2", acid=None)

    pending = acid_session_service.create_acid_session_service(
        db_session, _acid_create(f2.import_file_id, "PENDING"), user="tester"
    )
    assert pending.acid_number == "PENDING"

    with pytest.raises(HTTPException) as exc:
        acid_session_service.create_acid_session_service(
            db_session, _acid_create(f2.import_file_id, PERSIAN_ACID, version=pending.version), user="tester"
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(f2)
    assert f2.acid_number is None
    sess = db_session.query(AcidRegistrationSession).filter_by(acid_id=pending.acid_id).one()
    assert sess.acid_number == "PENDING"


def test_acid_session_update_rejects_and_rolls_back_on_import_file_dup(db_session):
    _create_file(db_session, "F-AS3-1", acid=ASCII_ACID)
    f2 = _create_file(db_session, "F-AS3-2", acid=None)

    pending = acid_session_service.create_acid_session_service(
        db_session, _acid_create(f2.import_file_id, "PENDING"), user="tester"
    )

    with pytest.raises(HTTPException) as exc:
        acid_session_service.update_acid_session_service(
            db_session,
            pending.acid_id,
            AcidRegistrationUpdate(acid_number=HYPHENATED_ACID, version=pending.version),
            user="tester",
        )
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(f2)
    assert f2.acid_number is None
    sess = db_session.query(AcidRegistrationSession).filter_by(acid_id=pending.acid_id).one()
    assert sess.acid_number == "PENDING"


def test_acid_session_sync_allows_split_child_sharing_parent_acid(db_session):
    parent = _create_file(db_session, "F-ASS-P", acid=ASCII_ACID)
    child = _create_file(db_session, "F-ASS-C", acid=None, parent_id=parent.import_file_id)

    sess = acid_session_service.create_acid_session_service(
        db_session, _acid_create(child.import_file_id, ARABIC_INDIC_ACID), user="tester"
    )
    db_session.refresh(child)
    assert sess.acid_number == ASCII_ACID
    assert child.acid_number == ASCII_ACID


# ---------------------------------------------------------------------------
# 5. Smart Document Upload apply_extracted_invoice_service
# ---------------------------------------------------------------------------

def test_sdu_apply_invoice_rejects_non_split_dup_and_allows_split_child(db_session):
    parent = _create_file(db_session, "F-SDU-P", acid=ASCII_ACID)
    unrelated = _create_file(db_session, "F-SDU-U", acid=None)
    child = _create_file(db_session, "F-SDU-C", acid=None, parent_id=parent.import_file_id)

    def _apply(target_id: int, acid_val: str):
        return apply_extracted_invoice_service(
            db_session,
            ApplyInvoiceRequest(
                import_file_id=target_id,
                invoice_data=InvoiceApplyData(
                    invoice_number="INV-SDU-1",
                    invoice_value=1500.0,
                    acid_number=acid_val,
                    items=[],
                    save_as_draft=True,
                ),
            ),
            user="tester",
        )

    with pytest.raises(HTTPException) as exc:
        _apply(unrelated.import_file_id, ARABIC_INDIC_ACID)
    _assert_doc_acid_conflict(exc.value)
    db_session.refresh(unrelated)
    assert unrelated.acid_number is None

    res = _apply(child.import_file_id, PERSIAN_ACID)
    assert res["applied"] is True
    db_session.refresh(child)
    assert child.acid_number == ASCII_ACID


# ---------------------------------------------------------------------------
# 6. Direct repository create/update normalization & guard
# ---------------------------------------------------------------------------

def test_repo_create_and_update_normalize_and_reject_non_split_dup(db_session):
    _create_file(db_session, "F-RP0-1", acid=ASCII_ACID)

    with pytest.raises(HTTPException) as exc_create:
        if_repo.create_import_file(
            db_session,
            {
                "custom_file_number": "F-RP0-2",
                "company_name": "Delta",
                "supplier_name": "Shanghai",
                "shipment_mode": "Sea FCL",
                "acid_number": ARABIC_INDIC_ACID,
                "current_module": "M",
                "current_stage": "S",
                "progress_percent": 0.0,
                "next_action": "N",
                "status": "Open",
                "created_by": "tester",
                "updated_by": "tester",
            },
        )
    _assert_doc_acid_conflict(exc_create.value)

    f_other = if_repo.create_import_file(
        db_session,
        {
            "custom_file_number": "F-RP0-3",
            "company_name": "Delta",
            "supplier_name": "Shanghai",
            "shipment_mode": "Sea FCL",
            "acid_number": OTHER_ARABIC_ACID,
            "current_module": "M",
            "current_stage": "S",
            "progress_percent": 0.0,
            "next_action": "N",
            "status": "Open",
            "created_by": "tester",
            "updated_by": "tester",
        },
    )
    assert f_other.acid_number == OTHER_ASCII_ACID

    with pytest.raises(HTTPException) as exc_upd:
        if_repo.update_import_file(db_session, f_other.import_file_id, {"acid_number": HYPHENATED_ACID})
    _assert_doc_acid_conflict(exc_upd.value)

    db_session.refresh(f_other)
    assert f_other.acid_number == OTHER_ASCII_ACID


# ---------------------------------------------------------------------------
# 7. Valid split-shipment connected component sharing
# ---------------------------------------------------------------------------

def test_valid_split_component_sharing_parent_child_sibling_grandchild(db_session):
    root = _create_file(db_session, "F-SP-ROOT", acid=ASCII_ACID)
    child1 = _create_file(db_session, "F-SP-C1", acid=ARABIC_INDIC_ACID, parent_id=root.import_file_id)
    child2 = _create_file(db_session, "F-SP-C2", acid=HYPHENATED_ACID, parent_id=root.import_file_id)
    grandchild = _create_file(db_session, "F-SP-GC", acid=PERSIAN_ACID, parent_id=child1.import_file_id)

    assert root.acid_number == child1.acid_number == child2.acid_number == grandchild.acid_number == ASCII_ACID

    # Updating root's ACID back to same normalized ACID still passes
    updated_root = if_svc.update_import_file_service(
        db_session,
        root.import_file_id,
        ImportFileUpdate(acid_number=PERSIAN_ACID, version=root.version),
        actor="tester",
    )
    assert updated_root.acid_number == ASCII_ACID

    # Unrelated file still blocked
    with pytest.raises(HTTPException) as exc:
        _create_file(db_session, "F-SP-UNREL", acid=ASCII_ACID)
    _assert_doc_acid_conflict(exc.value)


# ---------------------------------------------------------------------------
# 8. Placeholders & soft-deleted / restore rules
# ---------------------------------------------------------------------------

def test_placeholders_always_allowed_concurrently(db_session):
    for idx, placeholder in enumerate([None, "", "   ", "PENDING", "pending", "REQUESTED", " draft "], start=1):
        f = _create_file(db_session, f"F-PH-{idx}", acid=placeholder)
        assert f.is_active is True


def test_soft_deleted_ignored_and_restore_conflict_blocked(db_session):
    f1 = _create_file(db_session, "F-SD-1", acid=ASCII_ACID)
    assert if_repo.soft_delete_import_file(db_session, f1.import_file_id) is True

    # Soft-deleted f1 does NOT block creating f2 with the same ACID
    f2 = _create_file(db_session, "F-SD-2", acid=ARABIC_INDIC_ACID)
    assert f2.acid_number == ASCII_ACID

    # Hypothetical restore of soft-deleted f1 (unrelated to active f2) MUST raise 409 DOC_ACID_CONFLICT
    with pytest.raises(HTTPException) as exc:
        if_validators.validate_no_duplicate_import_file_acid(
            db_session,
            f1.acid_number,
            current_file_id=f1.import_file_id,
            parent_import_file_id=f1.parent_import_file_id,
            treat_current_as_active=True,
        )
    _assert_doc_acid_conflict(exc.value)

    # Soft-deleted bridge node does NOT connect two unrelated active files
    bridge = _create_file(db_session, "F-SD-BR", acid=None)
    left = _create_file(db_session, "F-SD-L", acid=OTHER_ASCII_ACID, parent_id=bridge.import_file_id)
    assert left.acid_number == OTHER_ASCII_ACID
    assert if_repo.soft_delete_import_file(db_session, bridge.import_file_id) is True

    with pytest.raises(HTTPException) as exc_bridge:
        _create_file(db_session, "F-SD-R", acid=OTHER_ASCII_ACID, parent_id=bridge.import_file_id)
    _assert_doc_acid_conflict(exc_bridge.value, expected_masked="1234***6789")


def test_soft_delete_bridge_node_separating_shared_acid_rejected(db_session):
    # A (ACID) <- B (None) <- C (ACID): soft-deleting B would orphan A and C across disconnected components
    a = _create_file(db_session, "F-SDB-A", acid=ASCII_ACID)
    b = _create_file(db_session, "F-SDB-B", acid=None, parent_id=a.import_file_id)
    c = _create_file(db_session, "F-SDB-C", acid=ARABIC_INDIC_ACID, parent_id=b.import_file_id)

    with pytest.raises(HTTPException) as exc:
        if_repo.soft_delete_import_file(db_session, b.import_file_id)
    _assert_doc_acid_conflict(exc.value)

    db_session.refresh(b)
    assert b.is_active is True

    # Soft-deleting leaf C first removes the conflict, after which soft-deleting B is allowed
    assert if_repo.soft_delete_import_file(db_session, c.import_file_id) is True
    assert if_repo.soft_delete_import_file(db_session, b.import_file_id) is True
    db_session.refresh(b)
    db_session.refresh(c)
    assert b.is_active is False
    assert c.is_active is False
