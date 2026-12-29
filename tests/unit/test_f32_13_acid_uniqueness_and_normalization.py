"""
Tests for F32:13 (OWN-02 / DEC-ACID-03 / DEC-ACID-05):
1. Partial unique index `uq_acid_sessions_active_number` on `acid_registration_sessions`:
   - Allows multiple active placeholder rows ('', 'PENDING', 'REQUESTED', 'DRAFT', case/trim insensitive).
   - Rejects duplicate active issued 19-digit ACID numbers (IntegrityError at DB layer, HTTP 409 at service layer).
   - Allows an inactive (is_active=0) session to share the same 19-digit ACID as an active session.
   - Alembic migration upgrade -> downgrade -> upgrade -> upgrade is clean and idempotent.
   - Pre-check fails loudly on pre-existing active duplicates without deleting or deactivating rows.
   - `import_files.acid_number` has NO blocking DB unique index (split-shipment safety via parent_import_file_id).
2. Unified Arabic-Indic / Persian digit normalization & strict ASCII 19-digit validation:
   - Arabic-Indic and Persian digits and spaces/hyphens normalize to ASCII 19 digits on create, upsert, and update.
   - Non-ASCII digits like superscript '²', letters, or trailing garbage are rejected.
   - Normalized duplicate collides properly with an existing ASCII session.
   - `_check_acid_conflict` normalizes both sides before comparing.
3. `smart_email_listener` exact normalized 19-digit ACID match:
   - Rejects 11-char prefix match.
   - Accepts exact normalized 19-digit match (including Arabic-Indic input).
   - Rejects ambiguous (>1 matching active ImportFile or >1 distinct CustomsDeclarationDraft.import_file_id).
4. `DOC_ACID_AMBIGUOUS` registered in all 4 catalogs and returned by `process_nafeza_bank_link_message_service`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.common import acid_rules, system_messages
from modules.customs_clearance.schemas import NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import process_nafeza_bank_link_message_service
from modules.import_documentation import acid_session_service
from modules.import_documentation.doc_common import _check_acid_conflict
from modules.import_documentation.model import AcidRegistrationSession, CustomsDeclarationDraft
from modules.import_documentation.schemas import AcidRegistrationCreate, AcidRegistrationUpdate
from modules.import_documentation.validators import validate_acid_number
from modules.import_files.model import ImportFile
from modules.smart_email_listener.repository import find_matching_import_file


ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = ROOT / "alembic.ini"
MIGRATION_REV = "d6e8f0a2b4c7"
PREV_REV = "c5d7e9f1a3b6"
INDEX_NAME = "uq_acid_sessions_active_number"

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

ASCII_ACID = "5281534391025810014"
ARABIC_INDIC_ACID = "٥٢٨١٥٣٤٣٩١٠٢٥٨١٠٠١٤"
PERSIAN_ACID = "۵۲۸۱۵۳۴۳۹۱۰۲۵۸۱۰۰۱۴"
HYPHENATED_ACID = "52815-34391 02581-0014"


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
    for fid, code in [(1, "IMP-2026-0001"), (2, "IMP-2026-0002"), (3, "IMP-2026-0003")]:
        seed.add(
            ImportFile(
                import_file_id=fid,
                import_file_code=code,
                custom_file_number=f"FILE-2026-{fid:03d}",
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


def _make_session_row(
    acid_code: str,
    acid_number: str,
    import_file_id: int | None = None,
    is_active: bool = True,
) -> AcidRegistrationSession:
    today = date.today()
    return AcidRegistrationSession(
        acid_code=acid_code,
        acid_number=acid_number,
        import_file_id=import_file_id,
        importer_name="Delta",
        importer_tax_id="100-200-300",
        exporter_name="Shanghai",
        exporter_reg_id="EXP-CN-1",
        exporter_country="China",
        proforma_invoice_no="PI-1",
        pol_name="Shanghai",
        pod_name="Alexandria",
        requested_date=today - timedelta(days=5),
        generated_date=today - timedelta(days=2) if acid_number.isdigit() else None,
        expiry_date=today + timedelta(days=90),
        status="Verified" if acid_number.isdigit() else "Requested",
        is_active=is_active,
    )


def _acid_create_schema(import_file_id: int, acid_number: str) -> AcidRegistrationCreate:
    today = date.today()
    return AcidRegistrationCreate(
        import_file_id=import_file_id,
        acid_number=acid_number,
        requested_date=today - timedelta(days=5),
        generated_date=today - timedelta(days=2),
        expiry_date=today + timedelta(days=90),
        **ACID_COMMON,
    )


def _make_alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["url"] = f"sqlite:///{db_path.as_posix()}"
    cfg.attributes["configure_logger"] = False
    return cfg


def _create_minimal_acid_sessions_db(db_path: Path, version_num: str = PREV_REV) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        conn.execute("INSERT INTO alembic_version (version_num) VALUES (?)", (version_num,))
        conn.execute(
            """
            CREATE TABLE acid_registration_sessions (
                acid_id INTEGER PRIMARY KEY AUTOINCREMENT,
                acid_code VARCHAR(50) NOT NULL UNIQUE,
                acid_number VARCHAR(50) NOT NULL,
                import_file_id INTEGER,
                is_active BOOLEAN NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE import_files (
                import_file_id INTEGER PRIMARY KEY AUTOINCREMENT,
                import_file_code VARCHAR(50) NOT NULL UNIQUE,
                acid_number VARCHAR(50),
                parent_import_file_id INTEGER,
                is_partial_shipment BOOLEAN NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT 1
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 1. Partial unique index + Alembic migration lifecycle & pre-check
# ---------------------------------------------------------------------------

def test_alembic_upgrade_downgrade_upgrade_idempotent(tmp_path):
    db_path = tmp_path / "mig_acid.db"
    _create_minimal_acid_sessions_db(db_path, version_num=PREV_REV)
    cfg = _make_alembic_cfg(db_path)

    command.upgrade(cfg, MIGRATION_REV)
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    try:
        idxs = {i["name"] for i in inspect(engine).get_indexes("acid_registration_sessions")}
        assert INDEX_NAME in idxs
        # import_files.acid_number MUST NOT get a blocking unique index (split shipments)
        imp_unique_idxs = [
            i["name"]
            for i in inspect(engine).get_indexes("import_files")
            if i.get("unique") and "acid_number" in (i.get("column_names") or [])
        ]
        assert imp_unique_idxs == []
    finally:
        engine.dispose()

    # Downgrade removes index cleanly
    command.downgrade(cfg, PREV_REV)
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    try:
        idxs = {i["name"] for i in inspect(engine).get_indexes("acid_registration_sessions")}
        assert INDEX_NAME not in idxs
    finally:
        engine.dispose()

    # Upgrade twice is idempotent
    command.upgrade(cfg, MIGRATION_REV)
    command.upgrade(cfg, MIGRATION_REV)
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    try:
        idxs = {i["name"] for i in inspect(engine).get_indexes("acid_registration_sessions")}
        assert INDEX_NAME in idxs
    finally:
        engine.dispose()


def test_alembic_precheck_fails_loudly_on_duplicates_without_deleting_rows(tmp_path):
    db_path = tmp_path / "dup_acid.db"
    _create_minimal_acid_sessions_db(db_path, version_num=PREV_REV)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 1)",
            ("ACID-2026-001", ASCII_ACID, 1),
        )
        conn.execute(
            "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 1)",
            ("ACID-2026-002", ASCII_ACID, 2),
        )
        conn.commit()
    finally:
        conn.close()

    cfg = _make_alembic_cfg(db_path)
    with pytest.raises(RuntimeError, match="duplicate active"):
        command.upgrade(cfg, MIGRATION_REV)

    # Verify NO rows were deleted or deactivated
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT acid_code, acid_number, is_active FROM acid_registration_sessions ORDER BY acid_code"
        ).fetchall()
        assert len(rows) == 2
        assert all(r[2] == 1 for r in rows)
    finally:
        conn.close()


def test_db_partial_unique_index_rules(tmp_path):
    db_path = tmp_path / "rules_acid.db"
    _create_minimal_acid_sessions_db(db_path, version_num=PREV_REV)
    command.upgrade(_make_alembic_cfg(db_path), MIGRATION_REV)

    conn = sqlite3.connect(str(db_path))
    try:
        # Pending placeholders must NOT collide
        for i, placeholder in enumerate(["PENDING", "pending", " REQUESTED ", "draft", ""], start=1):
            conn.execute(
                "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 1)",
                (f"ACID-P-{i}", placeholder, i),
            )
        # Active issued ACID + inactive duplicate must NOT collide
        conn.execute(
            "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 1)",
            ("ACID-ACT-1", ASCII_ACID, 10),
        )
        conn.execute(
            "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 0)",
            ("ACID-INACT-1", ASCII_ACID, 11),
        )
        conn.commit()

        # Second active issued ACID with the same number MUST raise IntegrityError
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO acid_registration_sessions (acid_code, acid_number, import_file_id, is_active) VALUES (?, ?, ?, 1)",
                ("ACID-ACT-2", ASCII_ACID, 12),
            )
    finally:
        conn.close()


def test_orm_model_enforces_partial_unique_index(db_factory):
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        db.add(_make_session_row("ACID-P-1", "PENDING", import_file_id=1, is_active=True))
        db.add(_make_session_row("ACID-P-2", "PENDING", import_file_id=2, is_active=True))
        db.add(_make_session_row("ACID-A-1", ASCII_ACID, import_file_id=1, is_active=True))
        db.add(_make_session_row("ACID-I-1", ASCII_ACID, import_file_id=2, is_active=False))
        db.commit()

        db.add(_make_session_row("ACID-A-2", ASCII_ACID, import_file_id=3, is_active=True))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_split_shipments_can_share_acid_on_import_files(db_factory):
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        parent = db.query(ImportFile).filter_by(import_file_id=1).one()
        parent.acid_number = ASCII_ACID
        parent.is_partial_shipment = True
        child = db.query(ImportFile).filter_by(import_file_id=2).one()
        child.parent_import_file_id = parent.import_file_id
        child.parent_file_code = parent.import_file_code
        child.is_partial_shipment = True
        child.acid_number = ASCII_ACID
        db.commit()
        assert parent.acid_number == child.acid_number == ASCII_ACID
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. Normalization & strict ASCII 19-digit validation + service 409 duplicate
# ---------------------------------------------------------------------------

def test_normalize_acid_value_and_strict_ascii_validation():
    assert acid_rules.normalize_acid_value(ARABIC_INDIC_ACID) == ASCII_ACID
    assert acid_rules.normalize_acid_value(PERSIAN_ACID) == ASCII_ACID
    assert acid_rules.normalize_acid_value(HYPHENATED_ACID) == ASCII_ACID
    assert acid_rules.normalize_acid_value("  pending  ") == "PENDING"

    assert validate_acid_number(ARABIC_INDIC_ACID) == ASCII_ACID
    assert validate_acid_number(PERSIAN_ACID) == ASCII_ACID
    assert validate_acid_number(HYPHENATED_ACID) == ASCII_ACID

    # Unicode superscript digit passes Python .isdigit() but MUST be rejected by .isascii()
    with pytest.raises(HTTPException) as exc:
        validate_acid_number("528153439102581001²")
    assert exc.value.status_code == 400

    # Trailing letters must NOT be stripped into a valid 19-digit number
    with pytest.raises(HTTPException) as exc:
        validate_acid_number("5281534391025810014ABC")
    assert exc.value.status_code == 400


def test_create_update_normalize_and_reject_duplicate_409(db_factory):
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        # Create with Arabic-Indic digits -> stored normalized ASCII
        res = acid_session_service.create_acid_session_service(
            db, _acid_create_schema(import_file_id=1, acid_number=ARABIC_INDIC_ACID), user="tester"
        )
        assert res.acid_number == ASCII_ACID

        # Another active session with hyphenated/Persian equivalent -> 409
        with pytest.raises(HTTPException) as exc:
            acid_session_service.create_acid_session_service(
                db, _acid_create_schema(import_file_id=2, acid_number=PERSIAN_ACID), user="tester"
            )
        assert exc.value.status_code == 409

        # Create pending session on file 2, then update with duplicate Arabic-Indic -> 409
        pending = acid_session_service.create_acid_session_service(
            db, _acid_create_schema(import_file_id=2, acid_number="PENDING"), user="tester"
        )
        with pytest.raises(HTTPException) as exc:
            acid_session_service.update_acid_session_service(
                db,
                pending.acid_id,
                AcidRegistrationUpdate(acid_number=HYPHENATED_ACID),
                user="tester",
            )
        assert exc.value.status_code == 409

        # Update with valid unique Arabic-Indic ACID -> persisted as ASCII
        other_ar = "١٢٣٤٥٦٧٨٩٠١٢٣٤٥٦٧٨٩"
        other_ascii = "1234567890123456789"
        updated = acid_session_service.update_acid_session_service(
            db,
            pending.acid_id,
            AcidRegistrationUpdate(acid_number=other_ar, generated_date=date.today() - timedelta(days=1)),
            user="tester",
        )
        assert updated.acid_number == other_ascii

        # _check_acid_conflict normalizes Arabic-Indic vs ASCII (same -> no conflict)
        _check_acid_conflict(db, 1, ARABIC_INDIC_ACID)
        with pytest.raises(HTTPException) as exc:
            _check_acid_conflict(db, 1, other_ar)
        assert exc.value.status_code == 409
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. smart_email_listener exact normalized 19-digit match
# ---------------------------------------------------------------------------

def test_email_listener_exact_match_rejects_prefix_and_ambiguity(db_factory):
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        f1 = db.query(ImportFile).filter_by(import_file_id=1).one()
        f1.acid_number = ASCII_ACID
        db.commit()

        # 11-char prefix MUST NOT match
        matched, _ = find_matching_import_file(db, acid_number=ASCII_ACID[:11])
        assert matched is None

        # Different trailing digits sharing the same 11-char prefix MUST NOT match
        same_prefix_other = ASCII_ACID[:11] + "99999999"
        matched, _ = find_matching_import_file(db, acid_number=same_prefix_other)
        assert matched is None

        # Exact normalized match (Arabic-Indic input) MUST match f1
        matched, reason = find_matching_import_file(db, acid_number=ARABIC_INDIC_ACID)
        assert matched is not None
        assert matched.import_file_id == 1
        assert ASCII_ACID in reason

        # Ambiguous ImportFile matches (>1 active) MUST be rejected
        f2 = db.query(ImportFile).filter_by(import_file_id=2).one()
        f2.acid_number = ASCII_ACID
        db.commit()
        matched, _ = find_matching_import_file(db, acid_number=ASCII_ACID)
        assert matched is None

        # Reset ImportFile.acid_number and test CustomsDeclarationDraft exact & ambiguity rules
        f1.acid_number = None
        f2.acid_number = None
        db.add(
            CustomsDeclarationDraft(
                declaration_code="DEC-F32-1A",
                import_file_id=1,
                acid_number=ASCII_ACID,
                declaration_status="Draft",
                is_active=True,
            )
        )
        db.add(
            CustomsDeclarationDraft(
                declaration_code="DEC-F32-1B",
                import_file_id=1,
                acid_number=ASCII_ACID,
                declaration_status="Draft",
                is_active=True,
            )
        )
        db.commit()

        # Two drafts pointing to the SAME import_file_id -> unambiguous
        matched, _ = find_matching_import_file(db, acid_number=ARABIC_INDIC_ACID)
        assert matched is not None
        assert matched.import_file_id == 1

        # Drafts pointing to TWO DISTINCT import_file_ids -> ambiguous -> reject
        db.add(
            CustomsDeclarationDraft(
                declaration_code="DEC-F32-2A",
                import_file_id=2,
                acid_number=ASCII_ACID,
                declaration_status="Draft",
                is_active=True,
            )
        )
        db.commit()
        matched, _ = find_matching_import_file(db, acid_number=ASCII_ACID)
        assert matched is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. DOC_ACID_AMBIGUOUS catalog parity & bank-link error code
# ---------------------------------------------------------------------------

def test_doc_acid_ambiguous_registered_in_all_four_catalogs():
    assert "DOC_ACID_AMBIGUOUS" in system_messages.CATALOG
    entry = system_messages.CATALOG["DOC_ACID_AMBIGUOUS"]
    assert "note" in entry
    assert "{acid_number}" in entry["note"]

    contract = json.loads((ROOT / "docs" / "system_message_codes.json").read_text(encoding="utf-8"))
    assert "DOC_ACID_AMBIGUOUS" in contract
    assert contract["DOC_ACID_AMBIGUOUS"]["params"] == ["acid_number"]

    ar_dart = (ROOT / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_ar.dart").read_text(encoding="utf-8")
    en_dart = (ROOT / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_en.dart").read_text(encoding="utf-8")
    assert "'DOC_ACID_AMBIGUOUS':" in ar_dart
    assert "'DOC_ACID_AMBIGUOUS':" in en_dart


def test_bank_link_lookup_emits_doc_acid_ambiguous(db_factory, monkeypatch):
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    SessionLocal, _ = db_factory
    db = SessionLocal()
    try:
        # Simulate pre-migration legacy DB that already contains two duplicate active sessions
        db.execute(text(f"DROP INDEX IF EXISTS {INDEX_NAME}"))
        db.add(_make_session_row("ACID-AMB-1", ASCII_ACID, import_file_id=1, is_active=True))
        db.add(_make_session_row("ACID-AMB-2", ASCII_ACID, import_file_id=2, is_active=True))
        db.commit()

        payload = NafezaBankLinkWebhookPayload(
            acid_number=ARABIC_INDIC_ACID,
            external_message_ref="NAF-AMB-001",
            source="NAFEZA_MTS",
            is_mock=True,
        )
        with pytest.raises(HTTPException) as exc:
            process_nafeza_bank_link_message_service(db, payload, user="nafeza_webhook")
        assert exc.value.status_code == 409
        assert exc.value.detail.get("code") == "DOC_ACID_AMBIGUOUS"
    finally:
        db.close()
