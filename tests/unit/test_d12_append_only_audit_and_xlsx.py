"""Comprehensive tests for D12: Append-Only Audit Trail, Editable Change Reasons & Shipment Timeline XLSX."""

from __future__ import annotations

import io
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import openpyxl
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditChangeReason, AuditLog
from modules.audit_logs.service import AuditLogService
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.common.errors import CodedHTTPException
from modules.common.excel_safe import escape_excel_cell
from modules.document_validity.report_export_service import _sanitize_excel_cell
from modules.file_closure.service import get_shipment_audit_timeline_service
from modules.file_closure.timeline_export_service import build_shipment_timeline_workbook
from modules.import_files.model import ImportFile
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def file_db(tmp_path):
    """Real SQLite file DB upgraded through Alembic to head so SQLite triggers are active."""
    db_file = tmp_path / "d12_test.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False
    command.stamp(cfg, "b4c6d8e0f2a5")
    # Run downgrade->upgrade so migration triggers and default seeded change reasons are installed.
    command.downgrade(cfg, "a3b5c7d9e1f4")
    command.upgrade(cfg, "b4c6d8e0f2a5")

    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = SessionLocal()
    seed_rbac(db)
    invalidate_permission_cache()
    try:
        yield db, engine, db_file, cfg
    finally:
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def _make_user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@example.com",
        full_name=username,
        hashed_password=hash_password("Passw0rd!23"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _client_for(db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_db():
        yield db

    main.app.dependency_overrides[get_db] = _override_db
    return TestClient(main.app, raise_server_exceptions=False)


# ─── 1. Append-only enforcement (ORM + SQLite Triggers) ──────────────────────

def test_audit_logs_rejects_orm_and_sqlite_update_delete(file_db):
    db, _engine, db_file, _cfg = file_db
    svc = AuditLogService(db)
    row = svc.log_activity(
        entity_type="ImportFile",
        entity_id=101,
        action="CREATE",
        performed_by="alice",
        new_data={"amount": 1000},
    )
    assert row.reason_code is None

    # ORM update blocked
    row.changes_summary = "tampered"
    with pytest.raises(ValueError, match="append-only"):
        db.commit()
    db.rollback()

    # ORM delete blocked
    fetched = db.query(AuditLog).filter(AuditLog.log_id == row.log_id).one()
    db.delete(fetched)
    with pytest.raises(ValueError, match="append-only"):
        db.commit()
    db.rollback()

    # Direct SQLite UPDATE and DELETE blocked by triggers
    conn = sqlite3.connect(db_file)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE audit_logs SET changes_summary = 'hack' WHERE log_id = ?", (row.log_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM audit_logs WHERE log_id = ?", (row.log_id,))
    finally:
        conn.close()


# ─── 2. Change reasons validation on log_value_change ────────────────────────

def test_log_value_change_enforces_active_reason_for_updates_only(file_db):
    db, _engine, _db_file, _cfg = file_db
    svc = AuditLogService(db)

    # Initial CREATE requires NO reason
    created_log = svc.log_value_change(
        entity_type="ImportFile",
        entity_id=55,
        action="CREATE",
        performed_by="creator",
        new_data={"fob": 5000},
        require_reason=True,
    )
    assert created_log.reason_code is None

    # UPDATE without reason -> 422 AUDIT_REASON_REQUIRED
    with pytest.raises(CodedHTTPException) as exc_missing:
        svc.log_value_change(
            entity_type="ImportFile",
            entity_id=55,
            action="UPDATE",
            performed_by="editor",
            field_name="estimated_cost",
            old_data={"estimated_cost": 5000},
            new_data={"estimated_cost": 5500},
            require_reason=True,
        )
    assert exc_missing.value.status_code == 422
    assert exc_missing.value.code == "AUDIT_REASON_REQUIRED"

    # UPDATE with unknown reason -> 422 AUDIT_REASON_INVALID
    with pytest.raises(CodedHTTPException) as exc_invalid:
        svc.log_value_change(
            entity_type="ImportFile",
            entity_id=55,
            action="UPDATE",
            performed_by="editor",
            reason_code="NO_SUCH_REASON",
            require_reason=True,
        )
    assert exc_invalid.value.status_code == 422
    assert exc_invalid.value.code == "AUDIT_REASON_INVALID"

    # UPDATE with inactive reason -> 422 AUDIT_REASON_INVALID
    inactive = AuditChangeReason(
        reason_code="OLD_DISABLED",
        label_en="Old",
        label_ar="قديم",
        is_active=False,
        sort_order=99,
        created_at=datetime.now(timezone.utc),
    )
    db.add(inactive)
    db.commit()
    with pytest.raises(CodedHTTPException) as exc_inactive:
        svc.log_value_change(
            entity_type="ImportFile",
            entity_id=55,
            action="UPDATE",
            performed_by="editor",
            reason_code="OLD_DISABLED",
            require_reason=True,
        )
    assert exc_inactive.value.status_code == 422
    assert exc_inactive.value.code == "AUDIT_REASON_INVALID"

    # UPDATE with active seeded reason -> persists all metadata
    updated_log = svc.log_value_change(
        entity_type="ImportFile",
        entity_id=55,
        action="UPDATE",
        performed_by="editor",
        field_name="estimated_cost",
        old_data={"estimated_cost": 5000},
        new_data={"estimated_cost": 5500},
        reason_code="SUPPLIER_REVISION",
        reason_note="Revised proforma attached",
        import_file_id=55,
        require_reason=True,
    )
    assert updated_log.reason_code == "SUPPLIER_REVISION"
    assert updated_log.reason_note == "Revised proforma attached"
    assert updated_log.import_file_id == 55
    assert updated_log.field_name == "estimated_cost"
    assert "5000" in (updated_log.old_values or "")
    assert "5500" in (updated_log.new_values or "")


# ─── 3. Editable change-reasons CRUD + RBAC + 409/422 ────────────────────────

def test_change_reasons_crud_rbac_and_validation(file_db, monkeypatch):
    db, _engine, _db_file, _cfg = file_db
    admin = _make_user(db, "admin_d12", "ADMIN")
    operator = _make_user(db, "op_d12", "LOGISTICS_OPERATOR")
    auditor = _make_user(db, "aud_d12", "AUDITOR_VIEWER")
    client = _client_for(db, monkeypatch)
    try:
        # Unauthenticated -> 401
        assert client.get("/api/v1/audit-logs/change-reasons").status_code == 401
        # Operator without audit_logs.view -> 403
        assert client.get("/api/v1/audit-logs/change-reasons", headers=_auth_header(operator)).status_code == 403
        # Auditor with audit_logs.view can GET, cannot POST/PUT/DELETE
        r_get = client.get("/api/v1/audit-logs/change-reasons", headers=_auth_header(auditor))
        assert r_get.status_code == 200
        codes = {item["reason_code"] for item in r_get.json()}
        assert {"DATA_CORRECTION", "CARRIER_UPDATE", "BANK_AMENDMENT", "SUPPLIER_REVISION", "CUSTOMS_ASSESSMENT", "FX_UPDATE", "OTHER"}.issubset(codes)

        assert client.post(
            "/api/v1/audit-logs/change-reasons",
            headers=_auth_header(auditor),
            json={"reason_code": "HACK", "label_en": "H", "label_ar": "هـ"},
        ).status_code == 403

        # Admin CREATE
        r_create = client.post(
            "/api/v1/audit-logs/change-reasons",
            headers=_auth_header(admin),
            json={"reason_code": "PORT_DELAY", "label_en": "Port Delay", "label_ar": "تأخير ميناء", "sort_order": 20},
        )
        assert r_create.status_code == 201, r_create.text
        created = r_create.json()
        reason_id = created["reason_id"]
        assert created["version"] == 1

        # Duplicate -> 409
        r_dup = client.post(
            "/api/v1/audit-logs/change-reasons",
            headers=_auth_header(admin),
            json={"reason_code": "PORT_DELAY", "label_en": "Dup", "label_ar": "مكرر"},
        )
        assert r_dup.status_code == 409

        # Explicit JSON null on NOT NULL field -> 422
        r_null = client.put(
            f"/api/v1/audit-logs/change-reasons/{reason_id}",
            headers=_auth_header(admin),
            json={"label_en": None},
        )
        assert r_null.status_code == 422

        # Valid UPDATE bumps version
        r_upd = client.put(
            f"/api/v1/audit-logs/change-reasons/{reason_id}",
            headers=_auth_header(admin),
            json={"label_en": "Port Congestion Delay", "version": 1},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["version"] == 2
        assert r_upd.json()["label_en"] == "Port Congestion Delay"

        # Soft disable via DELETE
        r_del = client.delete(f"/api/v1/audit-logs/change-reasons/{reason_id}", headers=_auth_header(admin))
        assert r_del.status_code == 200
        assert r_del.json()["is_active"] is False

        active_codes = {i["reason_code"] for i in client.get("/api/v1/audit-logs/change-reasons", headers=_auth_header(admin)).json()}
        assert "PORT_DELAY" not in active_codes
        all_codes = {i["reason_code"] for i in client.get("/api/v1/audit-logs/change-reasons?include_inactive=true", headers=_auth_header(admin)).json()}
        assert "PORT_DELAY" in all_codes
    finally:
        main.app.dependency_overrides.clear()


# ─── 4. Timeline merges audit revisions + XLSX export & formula safety ──────

def test_timeline_audit_revisions_and_xlsx_export_formula_safety(file_db, monkeypatch):
    db, _engine, _db_file, _cfg = file_db
    admin = _make_user(db, "admin_xlsx", "ADMIN")
    client = _client_for(db, monkeypatch)

    # Shared sanitizer check (reused by document_validity)
    assert escape_excel_cell("=cmd|'/C calc'!A0") == "'=cmd|'/C calc'!A0"
    assert _sanitize_excel_cell("  +1+1") == "'  +1+1"
    assert escape_excel_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert escape_excel_cell("\n=1+1") == "'\n=1+1"
    assert escape_excel_cell("\u00a0+1+1") == "'\u00a0+1+1"
    assert escape_excel_cell("bad\x00text\x07ok") == "badtextok"
    assert escape_excel_cell(123.45) == 123.45

    imp = ImportFile(
        import_file_code="IMP-D12-XLSX-01",
        company_name="=cmd|'calc'!A0",
        supplier_name="+SUM(1,2)",
        status="Open",
        file_opening_date=date(2026, 12, 1),
        notes="@HYPERLINK('evil')",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    AuditLogService(db).log_value_change(
        entity_type="ImportFile",
        entity_id=imp.import_file_id,
        action="UPDATE",
        performed_by="admin_xlsx",
        field_name="estimated_cost",
        old_data={"estimated_cost": 1000},
        new_data={"estimated_cost": 1250},
        reason_code="FX_UPDATE",
        reason_note="=1+1 formula note",
        import_file_id=imp.import_file_id,
        require_reason=True,
    )

    try:
        # 404 on missing file
        r_404 = client.get("/api/v1/file-closure/audit-timeline/999999/export.xlsx", headers=_auth_header(admin))
        assert r_404.status_code == 404

        timeline = get_shipment_audit_timeline_service(db, imp.import_file_id)
        assert len(timeline.audit_revisions) == 1
        assert timeline.audit_revisions[0].reason_code == "FX_UPDATE"
        assert timeline.audit_revisions[0].field_name == "estimated_cost"

        r_xlsx = client.get(
            f"/api/v1/file-closure/audit-timeline/{imp.import_file_id}/export.xlsx",
            headers=_auth_header(admin),
        )
        assert r_xlsx.status_code == 200
        assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in r_xlsx.headers["content-type"]

        wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content))
        assert "الملخص" in wb.sheetnames
        assert "خط السير" in wb.sheetnames
        assert "سجل التعديلات" in wb.sheetnames

        ws_sum = wb["الملخص"]
        # Company name formula payload neutralized as string starting with apostrophe
        assert ws_sum.cell(row=4, column=2).value == "'=cmd|'calc'!A0"
        assert ws_sum.cell(row=4, column=2).data_type == "s"
        assert ws_sum.cell(row=5, column=2).value == "'+SUM(1,2)"
        # Numeric free-days cell remains numeric
        assert isinstance(ws_sum.cell(row=12, column=2).value, (int, float))

        ws_rev = wb["سجل التعديلات"]
        assert ws_rev.cell(row=2, column=9).value == "FX_UPDATE"
        assert ws_rev.cell(row=2, column=10).value == "'=1+1 formula note"
        assert ws_rev.cell(row=2, column=10).data_type == "s"
        assert isinstance(ws_rev.cell(row=2, column=1).value, int)
        # Verify real datetime cell preserved
        assert isinstance(ws_rev.cell(row=2, column=2).value, datetime)
    finally:
        main.app.dependency_overrides.clear()


# ─── 5. Real Alembic Roundtrip + Full Metadata Parity ────────────────────────

def test_alembic_roundtrip_and_metadata_parity(tmp_path):
    db_file = tmp_path / "roundtrip_pr6a.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False

    command.stamp(cfg, "b4c6d8e0f2a5")
    # Downgrade to previous head
    command.downgrade(cfg, "a3b5c7d9e1f4")

    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        assert "audit_change_reasons" not in tables
        assert "morning_digest_runs" not in tables
        assert "trg_audit_logs_no_update" not in triggers
        assert "trg_audit_logs_no_delete" not in triggers

        # Insert pre-existing rows before upgrading
        conn.execute(
            "INSERT INTO audit_logs (entity_type, entity_id, action, performed_at, performed_by) VALUES ('Supplier', 1, 'CREATE', '2026-12-01 00:00:00', 'legacy')"
        )
        conn.execute(
            "INSERT INTO smart_tasks (task_code, title, task_type, priority, reminder_type, status, is_active, created_at, created_by, updated_at, updated_by) "
            "VALUES ('TSK-2026-9001', 'Legacy Task', 'Manual To-Do', 'Medium', 'General Reminder', 'Pending', 1, '2026-12-01 00:00:00', 'legacy', '2026-12-01 00:00:00', 'legacy')"
        )
        conn.commit()
    finally:
        conn.close()

    # Upgrade to b4c6d8e0f2a5
    command.upgrade(cfg, "b4c6d8e0f2a5")

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        inspector = inspect(engine)
        for tbl in ("audit_change_reasons", "audit_logs", "smart_tasks", "morning_digest_runs"):
            migrated_cols = {c["name"] for c in inspector.get_columns(tbl)}
            model_cols = set(Base.metadata.tables[tbl].columns.keys())
            assert migrated_cols == model_cols, f"Column mismatch on {tbl}: {migrated_cols ^ model_cols}"
    finally:
        engine.dispose()

    conn = sqlite3.connect(db_file)
    try:
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        assert {"trg_audit_logs_no_update", "trg_audit_logs_no_delete"}.issubset(triggers)
        assert conn.execute("SELECT COUNT(*) FROM audit_logs WHERE performed_by = 'legacy'").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM smart_tasks WHERE task_code = 'TSK-2026-9001'").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_change_reasons").fetchone()[0] >= 7
    finally:
        conn.close()
