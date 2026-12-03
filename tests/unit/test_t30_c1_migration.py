"""Tests for Wave C1 (T30 defensive GOEIC/steps/certifications tables + L5 CargoX mock columns)."""
import shutil
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

import main  # noqa: F401 - register all ORM models
from database import migration_runner
from database.database import Base
from modules.cargox.cargox_envelope_service import CargoXEnvelopeService
from modules.cargox.model import CargoXEnvelope
from modules.cargox.schemas import CargoXDocumentCreate, CargoXEnvelopeCreate
from utils.migration_linter import MigrationLinter


def test_single_alembic_head_and_linter():
    from alembic.script import ScriptDirectory

    head_rev = migration_runner.get_head_revision()
    script = ScriptDirectory.from_config(migration_runner.build_alembic_config())
    assert script.get_heads() == [head_rev]
    chain = [r.revision for r in script.walk_revisions("base", head_rev)]
    assert "f9c1d2e3a4b5" in chain
    assert script.get_revision("f9c1d2e3a4b5").down_revision == "c1a2b3d4e5f6"
    versions_dir = Path(__file__).resolve().parents[2] / "alembic" / "versions"
    is_safe, issues = MigrationLinter.lint_directory(versions_dir)
    assert is_safe, issues


def test_t30_defensively_creates_missing_goeic_and_certification_tables(tmp_path):
    db_file = tmp_path / "legacy_missing_goeic.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_file)
    conn.execute("DROP TABLE company_registration_steps")
    conn.execute("DROP TABLE company_goeic_registrations")
    conn.execute("DROP TABLE company_certifications")
    conn.commit()
    conn.close()

    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False
    command.stamp(cfg, "c1a2b3d4e5f6")
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "company_goeic_registrations",
            "company_registration_steps",
            "company_certifications",
        }.issubset(tables)
    finally:
        engine.dispose()


def test_c1_upgrades_existing_db_adds_mock_cols_and_backfills(tmp_path):
    db_copy = tmp_path / "c1_upgrade_copy.db"
    engine = create_engine(f"sqlite:///{db_copy.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    # Simulate a pre-C1 schema missing is_mock/is_simulated on cargox_envelopes & import_files
    conn = sqlite3.connect(db_copy)
    conn.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_mock")
    conn.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_simulated")
    conn.execute("ALTER TABLE import_files DROP COLUMN is_mock")
    conn.execute("ALTER TABLE import_files DROP COLUMN is_simulated")
    conn.commit()
    conn.close()

    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.attributes["url"] = f"sqlite:///{db_copy.as_posix()}"
    cfg.attributes["configure_logger"] = False
    command.stamp(cfg, "c1a2b3d4e5f6")
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_copy.as_posix()}")
    try:
        insp = inspect(engine)
        cx_cols = {c["name"] for c in insp.get_columns("cargox_envelopes")}
        if_cols = {c["name"] for c in insp.get_columns("import_files")}
        assert {"is_mock", "is_simulated"}.issubset(cx_cols)
        assert {"is_mock", "is_simulated"}.issubset(if_cols)
    finally:
        engine.dispose()


def test_c1_backfill_handles_spaced_and_compact_json_variants(tmp_path):
    db_copy = tmp_path / "c1_backfill_variants.db"
    engine = create_engine(f"sqlite:///{db_copy.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_copy)
    conn.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_mock")
    conn.execute("ALTER TABLE cargox_envelopes DROP COLUMN is_simulated")
    conn.execute("ALTER TABLE import_files DROP COLUMN is_mock")
    conn.execute("ALTER TABLE import_files DROP COLUMN is_simulated")
    base_cols = (
        "envelope_code, acid_number, importer_company_name, supplier_name, supplier_cargox_id, "
        "status, pki_signature, is_acid_verified, all_documents_sealed, manifest_payload, "
        "is_active, created_at, created_by, updated_at, updated_by"
    )
    rows = [
        ("ENV-SPACED-TRUE", "111", "Co", "Sup", "CX1", "ACCEPTED_BY_CUSTOMS", "SIG_OK", 1, 1, '{"mock": true, "is_simulated": true}', 1, "2026-12-01", "t", "2026-12-01", "t"),
        ("ENV-COMPACT-TRUE", "112", "Co", "Sup", "CX2", "ACCEPTED_BY_CUSTOMS", "SIG_OK", 1, 1, '{"mock":true,"is_simulated":true}', 1, "2026-12-01", "t", "2026-12-01", "t"),
        ("ENV-SPACED-FALSE", "113", "Co", "Sup", "CX3", "ACCEPTED_BY_CUSTOMS", "SIG_REAL", 1, 1, '{"mock": false, "is_simulated": false}', 1, "2026-12-01", "t", "2026-12-01", "t"),
        ("ENV-COMPACT-FALSE", "114", "Co", "Sup", "CX4", "ACCEPTED_BY_CUSTOMS", "SIG_REAL", 1, 1, '{"mock":false,"is_simulated":false}', 1, "2026-12-01", "t", "2026-12-01", "t"),
    ]
    for r in rows:
        conn.execute(f"INSERT INTO cargox_envelopes ({base_cols}) VALUES ({','.join('?' * 15)})", r)
    conn.commit()
    conn.close()

    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.attributes["url"] = f"sqlite:///{db_copy.as_posix()}"
    cfg.attributes["configure_logger"] = False
    command.stamp(cfg, "c1a2b3d4e5f6")
    command.upgrade(cfg, "head")

    conn = sqlite3.connect(db_copy)
    got = dict(conn.execute("SELECT envelope_code, (is_mock || ':' || is_simulated) FROM cargox_envelopes").fetchall())
    conn.close()
    assert got["ENV-SPACED-TRUE"] == "1:1"
    assert got["ENV-COMPACT-TRUE"] == "1:1"
    assert got["ENV-SPACED-FALSE"] == "0:0"
    assert got["ENV-COMPACT-FALSE"] == "0:0"


def test_cargox_envelope_persists_mock_columns_on_create():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        env = CargoXEnvelopeService.create_envelope(
            db,
            CargoXEnvelopeCreate(
                acid_number="7595528271020210010",
                importer_company_name="Test Co",
                supplier_name="Test Supplier",
                supplier_cargox_id="CX-TEST-01",
                documents=[
                    CargoXDocumentCreate(
                        doc_type="Commercial Invoice",
                        file_name="inv.pdf",
                        verified_against_acid=True,
                    )
                ],
                mode="MOCK",
            ),
            created_by="tester",
        )
        db.refresh(env)
        assert env.is_mock is True
        assert env.is_simulated is True
        assert CargoXEnvelopeService._is_simulated_envelope(env, mode="PRODUCTION") is True
    finally:
        db.close()
        engine.dispose()


def test_cargox_envelope_model_defaults_true_and_production_create_sets_false(monkeypatch):
    """Step 3a: CargoXEnvelope defaults is_mock/is_simulated to True, while PRODUCTION create sets False explicitly."""
    from datetime import datetime, timezone
    import modules.cargox.cargox_envelope_service as ces

    assert CargoXEnvelope.__table__.c.is_mock.default.arg is True
    assert CargoXEnvelope.__table__.c.is_simulated.default.arg is True

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        bare = CargoXEnvelope(
            envelope_code="CGX-DEFAULT-CHECK",
            acid_number="7595528271020210010",
            importer_company_name="Test Co",
            supplier_name="Test Supplier",
            supplier_cargox_id="CX-TEST-01",
            status="DRAFT",
            is_acid_verified=False,
            all_documents_sealed=False,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            created_by="tester",
            updated_by="tester",
        )
        db.add(bare)
        db.commit()
        db.refresh(bare)
        assert bare.is_mock is True
        assert bare.is_simulated is True

        monkeypatch.setenv("CARGOX_MOCK_MODE", "false")
        monkeypatch.setenv("EGY_TRUST_PKI_KEY", "live_pki_key_for_test")

        class _FakeLiveClient:
            def __init__(self, mode=None):
                self.mode = mode

            def create_envelope(self, acid_number, importer_company_code, foreign_exporter_cargox_id, document_types):
                return {
                    "blockchain_tx_hash": "0xliveproductiontx",
                    "pki_signature": {"pki_mode": "PRODUCTION"},
                    "mock": False,
                    "is_simulated": False,
                }

        monkeypatch.setattr(ces, "CargoXIntegrationClient", _FakeLiveClient)
        live_env = CargoXEnvelopeService.create_envelope(
            db,
            CargoXEnvelopeCreate(
                acid_number="7595528271020210011",
                importer_company_name="Live Co",
                supplier_name="Live Supplier",
                supplier_cargox_id="CX-LIVE-01",
                documents=[
                    CargoXDocumentCreate(
                        doc_type="Commercial Invoice",
                        file_name="inv.pdf",
                        verified_against_acid=True,
                    )
                ],
                mode="PRODUCTION",
            ),
            created_by="tester",
        )
        db.refresh(live_env)
        assert live_env.is_mock is False
        assert live_env.is_simulated is False
        assert CargoXEnvelopeService._is_simulated_envelope(live_env, mode="PRODUCTION") is False
    finally:
        db.close()
        engine.dispose()
