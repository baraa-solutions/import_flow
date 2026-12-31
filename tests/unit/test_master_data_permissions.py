"""RBAC permission audit & role-boundary tests for all 8 master-data routers (BEX-T09).

Verifies:
1. Every route mounted on `main.app` across all 8 master-data routers
   (`currencies`, `incoterms`, `projects`, `transport_locations`, `expense_catalog`,
   `suppliers`, `import_companies`, `external_service_providers`) carries a
   `require_permission(...)` dependency (0 unprotected routes).
2. Exact `master_data.*` role boundaries seeded from `modules/auth/seed_rbac.py`:
   - `AUDITOR_VIEWER`: `view` only (403 on create / edit / delete / import-excel)
   - `LOGISTICS_OPERATOR`: `view` + `create` (403 on edit / delete / import-excel)
   - `OPERATIONS_MANAGER`, `GENERAL_MANAGER`, `FINANCE_OFFICER`: `view` + `create` + `edit` (403 on delete)
   - `ADMIN`: full access
3. Spot-checks:
   - `POST /api/v1/currencies/rates` (403 for `LOGISTICS_OPERATOR` & `AUDITOR_VIEWER`)
   - `DELETE /api/v1/incoterm-responsibilities/{id}` (403 for `OPERATIONS_MANAGER`, `GENERAL_MANAGER`, `FINANCE_OFFICER`, `LOGISTICS_OPERATOR`, `AUDITOR_VIEWER`)
   - `POST .../import-excel` across all 5 entities (403 for `LOGISTICS_OPERATOR` & `AUDITOR_VIEWER`)
"""
from __future__ import annotations

from datetime import date
from typing import Iterable

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.permissions import get_user_effective_permissions, invalidate_permission_cache
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import ROLES_CONFIG, seed_rbac
from modules.currencies.model import Currency
from modules.currencies.service import clear_currency_cache
from modules.incoterms.model import CostItem, Incoterm, IncotermResponsibility
from modules.users.model import Role, User
from utils.cache_manager import memory_cache

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

MASTER_DATA_PREFIXES = (
    "/api/v1/currencies",
    "/api/v1/incoterms",
    "/api/v1/cost-items",
    "/api/v1/incoterm-responsibilities",
    "/api/v1/projects",
    "/api/v1/transport-locations",
    "/api/v1/expense-catalog",
    "/api/v1/suppliers",
    "/api/v1/import-companies",
    "/api/v1/external-service-providers",
)

IMPORT_EXCEL_URLS = (
    "/api/v1/import-companies/import-excel",
    "/api/v1/suppliers/import-excel",
    "/api/v1/external-service-providers/import-excel",
    "/api/v1/projects/import-excel",
    "/api/v1/transport-locations/import-excel",
)

MASTER_DATA_PERMS = {
    "master_data.view",
    "master_data.create",
    "master_data.edit",
    "master_data.delete",
}


def _extract_permission_codes(dependant) -> list[str]:
    """Recursively collects permission codes enforced by `require_permission(...)` dependencies."""
    codes: list[str] = []
    call = getattr(dependant, "call", None)
    if call is not None:
        qualname = getattr(call, "__qualname__", "")
        if "require_permission.<locals>.dependency" in qualname:
            closure = getattr(call, "__closure__", None) or ()
            freevars = getattr(call.__code__, "co_freevars", ())
            for name, cell in zip(freevars, closure):
                if name == "permission_code":
                    codes.append(str(cell.cell_contents))
        elif "require_any_permission.<locals>.dependency" in qualname:
            closure = getattr(call, "__closure__", None) or ()
            freevars = getattr(call.__code__, "co_freevars", ())
            for name, cell in zip(freevars, closure):
                if name == "codes":
                    codes.extend(str(c) for c in cell.cell_contents)
    for sub in getattr(dependant, "dependencies", ()) or ():
        codes.extend(_extract_permission_codes(sub))
    return codes


def _flatten_routes(routes: Iterable) -> list:
    """Flattens direct APIRoute objects and FastAPI `_IncludedRouter` wrappers."""
    flat: list = []
    for route in routes:
        if isinstance(route, APIRoute):
            flat.append(route)
        elif hasattr(route, "effective_route_contexts"):
            for ctx in route.effective_route_contexts():
                if hasattr(ctx, "path") and hasattr(ctx, "dependant"):
                    flat.append(ctx)
        elif hasattr(route, "original_router") and hasattr(route.original_router, "routes"):
            flat.extend(_flatten_routes(route.original_router.routes))
    return flat


def _iter_master_data_routes() -> list:
    routes: list = []
    for route in _flatten_routes(main.app.routes):
        if any(route.path == prefix or route.path.startswith(prefix + "/") for prefix in MASTER_DATA_PREFIXES):
            routes.append(route)
    return routes


def _make_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, session_factory


def _seed_role_users(db: Session) -> dict[str, tuple[User, dict[str, str]]]:
    seed_rbac(db)
    target_roles = (
        "ADMIN",
        "GENERAL_MANAGER",
        "OPERATIONS_MANAGER",
        "FINANCE_OFFICER",
        "LOGISTICS_OPERATOR",
        "AUDITOR_VIEWER",
    )
    users: dict[str, tuple[User, dict[str, str]]] = {}
    for role_code in target_roles:
        role = db.query(Role).filter(Role.role_code == role_code).first()
        assert role is not None, f"Expected role {role_code} to be seeded by seed_rbac()"
        user = User(
            username=f"rbac_{role_code.lower()}",
            full_name=f"RBAC {role_code}",
            email=f"{role_code.lower()}@example.test",
            hashed_password="not-used-in-jwt-test",
            role=role_code,
            role_id=role.role_id,
            is_active=True,
            token_version=0,
        )
        db.add(user)
        db.flush()
        token = create_access_token({"sub": str(user.user_id), "tv": user.token_version or 0})
        users[role_code] = (user, {"Authorization": f"Bearer {token}"})
    db.commit()
    invalidate_permission_cache()
    return users


def _seed_fixtures(db: Session) -> dict[str, int]:
    usd = Currency(
        currency_code="USD",
        currency_name="US Dollar",
        currency_symbol="$",
        is_base_currency=False,
        decimal_places=2,
        is_active=True,
    )
    incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", version="Incoterms 2020", is_active=True)
    cost_item = CostItem(cost_item_code="OFR", cost_item_name="Ocean Freight", cost_category="Freight", is_active=True)
    db.add_all([usd, incoterm, cost_item])
    db.flush()
    resp = IncotermResponsibility(
        incoterm_id=incoterm.incoterm_id,
        cost_item_id=cost_item.cost_item_id,
        responsible_party="Importer",
        included_in_incoterm=False,
        created_by="seed",
        updated_by="seed",
        is_active=True,
    )
    db.add(resp)
    db.commit()
    return {
        "currency_id": usd.currency_id,
        "incoterm_id": incoterm.incoterm_id,
        "responsibility_id": resp.responsibility_id,
        "responsibility_version": resp.version,
    }


@pytest.fixture()
def rbac_env(monkeypatch):
    monkeypatch.setenv("IMPORTFLOW_TEST_MODE", "1")
    engine, session_factory = _make_memory_db()
    db = session_factory()
    clear_currency_cache()
    memory_cache.clear_prefix("incoterms:")
    memory_cache.clear_prefix("transport_locations:")
    try:
        users = _seed_role_users(db)
        fixtures = _seed_fixtures(db)

        def _override_db():
            yield db

        main.app.dependency_overrides[get_db] = _override_db
        client = TestClient(main.app)
        yield client, db, users, fixtures
    finally:
        main.app.dependency_overrides.clear()
        clear_currency_cache()
        memory_cache.clear_prefix("incoterms:")
        memory_cache.clear_prefix("transport_locations:")
        invalidate_permission_cache()
        db.close()
        engine.dispose()


# ---------------------------------------------------------------------------
# 1. Static FastAPI route inspection: ZERO unprotected master-data routes
# ---------------------------------------------------------------------------

def test_all_master_data_routes_require_permission():
    routes = _iter_master_data_routes()
    assert len(routes) >= 80, f"Expected all 8 master-data routers to be mounted, found only {len(routes)} routes"

    unprotected: list[str] = []
    for route in routes:
        methods = ",".join(sorted((route.methods or set()) - {"HEAD", "OPTIONS"}))
        codes = _extract_permission_codes(route.dependant)
        if not codes:
            unprotected.append(f"{methods} {route.path}")

    assert unprotected == [], f"Unprotected master-data endpoints found: {unprotected}"


def test_sensitive_master_data_routes_pin_expected_permissions():
    route_perms: dict[tuple[str, str], set[str]] = {}
    for route in _iter_master_data_routes():
        for method in (route.methods or set()) - {"HEAD", "OPTIONS"}:
            route_perms[(method, route.path)] = set(_extract_permission_codes(route.dependant))

    for url in IMPORT_EXCEL_URLS:
        assert "master_data.edit" in route_perms[("POST", url)], f"{url} must require master_data.edit"

    assert "master_data.edit" in route_perms[("POST", "/api/v1/currencies/rates")]
    assert "master_data.delete" in route_perms[
        ("DELETE", "/api/v1/incoterm-responsibilities/{responsibility_id}")
    ]

    # Spot-check every DELETE route across master data requires master_data.delete
    delete_routes = [(m, p) for (m, p) in route_perms if m == "DELETE"]
    assert delete_routes
    for key in delete_routes:
        assert "master_data.delete" in route_perms[key], f"{key} must require master_data.delete"


# ---------------------------------------------------------------------------
# 2. Exact role boundaries against modules/auth/seed_rbac.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "role_code,expected_md_perms",
    [
        ("AUDITOR_VIEWER", {"master_data.view"}),
        ("LOGISTICS_OPERATOR", {"master_data.view", "master_data.create"}),
        ("OPERATIONS_MANAGER", {"master_data.view", "master_data.create", "master_data.edit"}),
        ("GENERAL_MANAGER", {"master_data.view", "master_data.create", "master_data.edit"}),
        ("FINANCE_OFFICER", {"master_data.view", "master_data.create", "master_data.edit"}),
        ("ADMIN", {"master_data.view", "master_data.create", "master_data.edit", "master_data.delete"}),
    ],
)
def test_seed_rbac_config_and_effective_permissions_match_boundaries(
    rbac_env, role_code: str, expected_md_perms: set[str]
):
    _client, db, users, _fixtures = rbac_env

    cfg = next(r for r in ROLES_CONFIG if r["code"] == role_code)
    if "*" in cfg["permissions"]:
        assert role_code == "ADMIN"
    else:
        cfg_md = {p for p in cfg["permissions"] if p in MASTER_DATA_PERMS}
        assert cfg_md == expected_md_perms

    user, _headers = users[role_code]
    effective = get_user_effective_permissions(db, user.user_id)
    effective_md = {p for p in effective if p in MASTER_DATA_PERMS}
    assert effective_md == expected_md_perms


# ---------------------------------------------------------------------------
# 3. End-to-end HTTP RBAC enforcement (real JWT tokens)
# ---------------------------------------------------------------------------

def _assert_allowed(resp, label: str) -> None:
    assert resp.status_code != 403, f"Expected {label} to pass RBAC, got 403: {resp.text}"
    assert resp.status_code != 401, f"Expected {label} to authenticate, got 401: {resp.text}"


@pytest.mark.parametrize(
    "role_code,can_create,can_edit,can_delete",
    [
        ("AUDITOR_VIEWER", False, False, False),
        ("LOGISTICS_OPERATOR", True, False, False),
        ("OPERATIONS_MANAGER", True, True, False),
        ("GENERAL_MANAGER", True, True, False),
        ("FINANCE_OFFICER", True, True, False),
        ("ADMIN", True, True, True),
    ],
)
def test_master_data_crud_role_matrix_http(
    rbac_env, role_code: str, can_create: bool, can_edit: bool, can_delete: bool
):
    client, _db, users, fixtures = rbac_env
    _user, headers = users[role_code]

    # view
    view_resp = client.get("/api/v1/transport-locations", headers=headers)
    assert view_resp.status_code == 200, view_resp.text

    # create
    create_payload = {
        "un_locode": f"EG{role_code[:3]}",
        "location_name": f"Port {role_code}",
        "location_type": "Sea Port",
        "country": "Egypt",
        "city": "Alexandria",
    }
    create_resp = client.post("/api/v1/transport-locations", headers=headers, json=create_payload)
    if can_create:
        _assert_allowed(create_resp, f"{role_code} create")
    else:
        assert create_resp.status_code == 403, create_resp.text

    # edit (spot-check: PUT transport location and POST /currencies/rates)
    edit_resp = client.put(
        "/api/v1/transport-locations/99999",
        headers=headers,
        json={"notes": "rbac-test"},
    )
    if can_edit:
        _assert_allowed(edit_resp, f"{role_code} edit")
    else:
        assert edit_resp.status_code == 403, edit_resp.text

    # delete
    delete_resp = client.delete(
        f"/api/v1/incoterm-responsibilities/{fixtures['responsibility_id']}",
        params={"version": fixtures["responsibility_version"]},
        headers=headers,
    )
    if can_delete:
        assert delete_resp.status_code == 200, delete_resp.text
    else:
        assert delete_resp.status_code == 403, delete_resp.text


@pytest.mark.parametrize(
    "role_code,allowed",
    [
        ("AUDITOR_VIEWER", False),
        ("LOGISTICS_OPERATOR", False),
        ("OPERATIONS_MANAGER", True),
        ("GENERAL_MANAGER", True),
        ("FINANCE_OFFICER", True),
        ("ADMIN", True),
    ],
)
def test_currency_rates_post_rbac_spot_check(rbac_env, role_code: str, allowed: bool):
    client, _db, users, fixtures = rbac_env
    _user, headers = users[role_code]

    resp = client.post(
        "/api/v1/currencies/rates",
        headers=headers,
        json={
            "currency_id": fixtures["currency_id"],
            "commercial_rate": 50.5,
            "customs_rate": 50.0,
            "effective_date": date.today().isoformat(),
        },
    )
    if allowed:
        assert resp.status_code == 201, resp.text
    else:
        assert resp.status_code == 403, resp.text


@pytest.mark.parametrize("url", IMPORT_EXCEL_URLS)
@pytest.mark.parametrize(
    "role_code,allowed",
    [
        ("AUDITOR_VIEWER", False),
        ("LOGISTICS_OPERATOR", False),
        ("OPERATIONS_MANAGER", True),
        ("GENERAL_MANAGER", True),
        ("FINANCE_OFFICER", True),
        ("ADMIN", True),
    ],
)
def test_all_five_import_excel_endpoints_rbac(rbac_env, url: str, role_code: str, allowed: bool):
    client, _db, users, _fixtures = rbac_env
    _user, headers = users[role_code]

    # Empty .xlsx passes RBAC and stops at 400 MD_IMPORT_CORRUPT_FILE for permitted roles,
    # while denied roles must be rejected immediately with 403 before upload processing runs.
    resp = client.post(
        url,
        headers=headers,
        files={"file": ("check.xlsx", b"", XLSX_MIME)},
    )
    if allowed:
        assert resp.status_code == 400, resp.text
        assert resp.json()["detail"]["code"] == "MD_IMPORT_CORRUPT_FILE"
    else:
        assert resp.status_code == 403, resp.text


def test_delete_incoterm_responsibility_denied_for_non_admin_roles(rbac_env):
    client, _db, users, fixtures = rbac_env
    rid = fixtures["responsibility_id"]
    for role_code in (
        "AUDITOR_VIEWER",
        "LOGISTICS_OPERATOR",
        "OPERATIONS_MANAGER",
        "GENERAL_MANAGER",
        "FINANCE_OFFICER",
    ):
        _user, headers = users[role_code]
        resp = client.delete(f"/api/v1/incoterm-responsibilities/{rid}", headers=headers)
        assert resp.status_code == 403, f"Expected 403 for {role_code}, got {resp.status_code}: {resp.text}"

    _admin, admin_headers = users["ADMIN"]
    resp = client.delete(
        f"/api/v1/incoterm-responsibilities/{rid}",
        params={"version": fixtures["responsibility_version"]},
        headers=admin_headers,
    )
    assert resp.status_code == 200, resp.text
