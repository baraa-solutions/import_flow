"""Focused unit tests for BEX-T04:
1. POST /api/v1/currencies/rates ignores spoofed data.created_by and records current_user.username.
2. DELETE /api/v1/incoterm-responsibilities/{id} soft-deletes (is_active=False, updated_by=actor),
   preserves master_data.delete permission, hides row from default list/matrix, and keeps row in DB.
3. Alembic migration f7c2e1a9d4b6 roundtrips cleanly (upgrade head -> downgrade -1 -> upgrade head)
   on an isolated temporary database.
"""
from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.router import get_current_user
from modules.common.audit_stamp import SYSTEM_ACTOR
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.router import router as currencies_router
from modules.currencies.schemas import ExchangeRateCreate
from modules.currencies.service import CurrencyService, clear_currency_cache
from modules.incoterms import repository as incoterms_repo
from modules.incoterms.model import CostItem, Incoterm, IncotermResponsibility
from modules.incoterms.router import incoterms_router
from modules.incoterms.service import get_all_responsibilities_service, get_matrix_for_incoterm_service
from modules.users.model import Permission, Role, RolePermission, User
from utils.cache_manager import memory_cache

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionLocal


def _seed_user_with_permissions(db, username: str, perm_codes: list[str]) -> User:
    role = Role(
        role_code=f"ROLE_{username.upper()}",
        name_en=f"Role {username}",
        name_ar=f"دور {username}",
        is_active=True,
    )
    db.add(role)
    db.flush()

    for code in perm_codes:
        perm = db.query(Permission).filter(Permission.permission_code == code).first()
        if not perm:
            action = code.split(".", 1)[-1]
            perm = Permission(
                permission_code=code,
                module_name="master_data",
                action=action,
                name_en=code,
                name_ar=code,
            )
            db.add(perm)
            db.flush()
        db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))

    user = User(
        username=username,
        full_name=f"User {username}",
        email=f"{username}@example.test",
        hashed_password="hashed",
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    invalidate_permission_cache()
    return user


def _build_client(db, user: User) -> TestClient:
    app = FastAPI()
    app.include_router(currencies_router)
    app.include_router(incoterms_router)

    def _override_db():
        yield db

    def _override_user():
        return user

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    return TestClient(app)


def test_post_exchange_rate_ignores_spoofed_created_by():
    engine, SessionLocal = _make_memory_db()
    db = SessionLocal()
    clear_currency_cache()
    memory_cache.clear_prefix("incoterms:")
    try:
        user = _seed_user_with_permissions(db, "alice_editor", ["master_data.edit"])
        usd = Currency(
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_base_currency=False,
            decimal_places=2,
            is_active=True,
        )
        db.add(usd)
        db.commit()
        db.refresh(usd)

        client = _build_client(db, user)
        resp = client.post(
            "/api/v1/currencies/rates",
            headers={"X-User-Name": user.username},
            json={
                "currency_id": usd.currency_id,
                "commercial_rate": 50.25,
                "customs_rate": 49.80,
                "effective_date": "2026-12-27",
                "created_by": "spoofed_admin",
            },
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["created_by"] == "alice_editor"

        db_row = db.query(ExchangeRate).filter(ExchangeRate.rate_id == body["rate_id"]).first()
        assert db_row is not None
        assert db_row.created_by == "alice_editor"
    finally:
        clear_currency_cache()
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def test_add_exchange_rate_blank_actor_defaults_to_system_actor():
    engine, SessionLocal = _make_memory_db()
    db = SessionLocal()
    clear_currency_cache()
    try:
        usd = Currency(
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_base_currency=False,
            decimal_places=2,
            is_active=True,
        )
        db.add(usd)
        db.commit()
        db.refresh(usd)

        service = CurrencyService(db)
        resp = service.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=50.0,
                customs_rate=49.0,
                effective_date=date(2026, 12, 27),
                created_by="spoofed_user",
            ),
            actor="   ",
        )
        assert resp.created_by == SYSTEM_ACTOR
    finally:
        clear_currency_cache()
        db.close()
        engine.dispose()


def test_delete_responsibility_soft_deletes_and_hides_from_defaults():
    engine, SessionLocal = _make_memory_db()
    db = SessionLocal()
    memory_cache.clear_prefix("incoterms:")
    try:
        viewer_only = _seed_user_with_permissions(db, "bob_viewer", ["master_data.view"])
        deleter = _seed_user_with_permissions(
            db, "carol_deleter", ["master_data.view", "master_data.delete"]
        )

        incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", version="Incoterms 2020")
        cost_item = CostItem(cost_item_code="OFR", cost_item_name="Ocean Freight", cost_category="Freight")
        db.add_all([incoterm, cost_item])
        db.flush()

        resp_row = IncotermResponsibility(
            incoterm_id=incoterm.incoterm_id,
            cost_item_id=cost_item.cost_item_id,
            responsible_party="Importer",
            included_in_incoterm=False,
            created_by="seed",
            updated_by="seed",
        )
        db.add(resp_row)
        db.commit()
        db.refresh(resp_row)
        rid = resp_row.responsibility_id
        rver = resp_row.version

        # Permission check: master_data.view alone must NOT be allowed to delete
        viewer_client = _build_client(db, viewer_only)
        denied = viewer_client.delete(
            f"/api/v1/incoterm-responsibilities/{rid}",
            params={"version": rver},
            headers={"X-User-Name": viewer_only.username},
        )
        assert denied.status_code == 403, denied.text

        # Authorized delete soft-deletes and stamps updated_by
        deleter_client = _build_client(db, deleter)
        deleted = deleter_client.delete(
            f"/api/v1/incoterm-responsibilities/{rid}",
            params={"version": rver},
            headers={"X-User-Name": deleter.username},
        )
        assert deleted.status_code == 200, deleted.text
        body = deleted.json()
        assert body["is_active"] is False

        # Row remains in DB with is_active=False and updated_by=actor
        db.expire_all()
        stored = db.query(IncotermResponsibility).filter_by(responsibility_id=rid).first()
        assert stored is not None
        assert stored.is_active is False
        assert stored.updated_by == "carol_deleter"

        # Hidden from default list & matrix APIs
        assert (
            deleter_client.get(
                "/api/v1/incoterm-responsibilities",
                headers={"X-User-Name": deleter.username},
            ).json()
            == []
        )
        assert (
            deleter_client.get(
                f"/api/v1/incoterm-responsibilities/matrix/{incoterm.incoterm_id}",
                headers={"X-User-Name": deleter.username},
            ).json()
            == []
        )

        # Hidden from default repo/service, visible when include_inactive=True
        assert incoterms_repo.get_all_responsibilities(db) == []
        assert incoterms_repo.get_matrix_for_incoterm(db, incoterm.incoterm_id) == []
        assert get_all_responsibilities_service(db) == []
        assert get_matrix_for_incoterm_service(db, incoterm.incoterm_id) == []
        assert len(incoterms_repo.get_all_responsibilities(db, include_inactive=True)) == 1
        assert len(incoterms_repo.get_matrix_for_incoterm(db, incoterm.incoterm_id, include_inactive=True)) == 1
        assert len(get_all_responsibilities_service(db, include_inactive=True)) == 1
        assert len(get_matrix_for_incoterm_service(db, incoterm.incoterm_id, include_inactive=True)) == 1
    finally:
        memory_cache.clear_prefix("incoterms:")
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def test_migration_f7c2e1a9d4b6_roundtrip_on_temp_db(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "bex_t04_mig.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False
    monkeypatch.setenv("DATABASE_PATH", str(db_file))

    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1
    assert "f7c2e1a9d4b6" in {rev.revision for rev in script.walk_revisions()}
    assert script.get_revision("f7c2e1a9d4b6").down_revision == "be26ad451c39"

    # Stamp at previous head on a fresh isolated temp DB with a pre-migration
    # incoterm_responsibilities table (without is_active), then verify
    # upgrade -> downgrade -> re-upgrade roundtrip for f7c2e1a9d4b6 cleanly.
    engine = create_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE incoterm_responsibilities (
                        responsibility_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        incoterm_id INTEGER NOT NULL,
                        cost_item_id INTEGER NOT NULL,
                        responsible_party VARCHAR(20) NOT NULL,
                        included_in_incoterm BOOLEAN NOT NULL DEFAULT 0,
                        notes VARCHAR(300),
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        created_by VARCHAR(100),
                        updated_by VARCHAR(100)
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO incoterm_responsibilities
                    (incoterm_id, cost_item_id, responsible_party, included_in_incoterm, created_at, updated_at)
                    VALUES (1, 1, 'Importer', 0, '2026-01-01 00:00:00', '2026-01-01 00:00:00')
                    """
                )
            )
            cols_before = {c["name"] for c in inspect(conn).get_columns("incoterm_responsibilities")}
            assert "is_active" not in cols_before

        command.stamp(cfg, "be26ad451c39")
        command.upgrade(cfg, "f7c2e1a9d4b6")
        with engine.connect() as conn:
            cols_after_up = {c["name"] for c in inspect(conn).get_columns("incoterm_responsibilities")}
            assert "is_active" in cols_after_up
            val = conn.execute(text("SELECT is_active FROM incoterm_responsibilities LIMIT 1")).scalar()
            assert val in (1, True)

        command.downgrade(cfg, "be26ad451c39")
        with engine.connect() as conn:
            cols_after_down = {c["name"] for c in inspect(conn).get_columns("incoterm_responsibilities")}
            assert "is_active" not in cols_after_down

        command.upgrade(cfg, "f7c2e1a9d4b6")
        with engine.connect() as conn:
            cols_after_reup = {c["name"] for c in inspect(conn).get_columns("incoterm_responsibilities")}
            assert "is_active" in cols_after_reup
            val = conn.execute(text("SELECT is_active FROM incoterm_responsibilities LIMIT 1")).scalar()
            assert val in (1, True)
    finally:
        engine.dispose()
