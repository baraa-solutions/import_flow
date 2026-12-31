"""Unit tests for customs tariff routes permissions and route ordering (BE67-T01).

Tests:
1. Strict RBAC enforcement across all customs tariff endpoints.
2. Unauthenticated access returns 401.
3. Users with `customs_tariff.view` (e.g. AUDITOR_VIEWER) can view but cannot edit or simulate.
4. Users with `customs_tariff.edit` and `customs_clearance.update` (e.g. CUSTOMS_OFFICER) pass permission checks.
5. Users without permissions (e.g. LOGISTICS_OPERATOR) get 403 Forbidden.
6. Route ordering: Static routes (/export-template, /fee-codes) are not shadowed by /{tariff_id}.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 registers models
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.customs_tariff.router import customs_tariff_router
from modules.users.model import Role, User


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    invalidate_permission_cache()
    session = factory()
    seed_rbac(session)
    session.close()
    yield factory
    invalidate_permission_cache()
    engine.dispose()


def _create_user_header(factory, username: str, role_code: str) -> dict:
    db = factory()
    try:
        role = db.query(Role).filter(Role.role_code == role_code).one()
        user = User(
            username=username,
            email=f"{username}@test.com",
            full_name=username,
            hashed_password=hash_password("Secret123!"),
            role=role.role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token({"sub": str(user.user_id), "role": user.role})
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


@pytest.fixture
def client(session_factory, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    app = FastAPI()
    app.include_router(customs_tariff_router)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def viewer_headers(session_factory):
    return _create_user_header(session_factory, "tariff_viewer", "AUDITOR_VIEWER")


@pytest.fixture
def customs_officer_headers(session_factory):
    return _create_user_header(session_factory, "tariff_officer", "CUSTOMS_OFFICER")


@pytest.fixture
def operator_headers(session_factory):
    return _create_user_header(session_factory, "tariff_operator", "LOGISTICS_OPERATOR")


def test_unauthenticated_requests_return_401(client):
    """Requests without token must return 401 Unauthorized."""
    endpoints = [
        ("GET", "/api/v1/customs-tariff"),
        ("GET", "/api/v1/customs-tariff/export-template"),
        ("GET", "/api/v1/customs-tariff/fee-codes"),
        ("POST", "/api/v1/customs-tariff"),
        ("PUT", "/api/v1/customs-tariff/1"),
        ("DELETE", "/api/v1/customs-tariff/1"),
        ("POST", "/api/v1/customs-tariff/simulate-file/1"),
    ]
    for method, path in endpoints:
        res = client.request(method, path)
        assert res.status_code == 401, f"{method} {path} returned {res.status_code}, expected 401"


def test_static_routes_not_shadowed_by_dynamic_tariff_id(client, viewer_headers):
    """Route order verification: static routes must return 200 and not 422 from /{tariff_id}."""
    resp_template = client.get("/api/v1/customs-tariff/export-template", headers=viewer_headers)
    assert resp_template.status_code == 200
    assert "text/csv" in resp_template.headers.get("content-type", "")

    resp_fee_codes = client.get("/api/v1/customs-tariff/fee-codes", headers=viewer_headers)
    assert resp_fee_codes.status_code == 200
    assert isinstance(resp_fee_codes.json(), list)


def test_viewer_can_access_view_routes(client, viewer_headers):
    """User with customs_tariff.view can access read endpoints."""
    # List endpoints return 200
    r1 = client.get("/api/v1/customs-tariff", headers=viewer_headers)
    assert r1.status_code == 200

    r2 = client.get("/api/v1/customs-tariff/", headers=viewer_headers)
    assert r2.status_code == 200

    # Non-existent item returns 404 (not 403 Forbidden)
    r3 = client.get("/api/v1/customs-tariff/9999", headers=viewer_headers)
    assert r3.status_code == 404

    r4 = client.get("/api/v1/customs-tariff/hs/0000.00.00", headers=viewer_headers)
    assert r4.status_code == 404

    r5 = client.get("/api/v1/customs-tariff/hs/0000.00.00/agreements", headers=viewer_headers)
    assert r5.status_code == 200

    r6 = client.get("/api/v1/customs-tariff/history/0000.00.00", headers=viewer_headers)
    assert r6.status_code == 200


def test_viewer_cannot_mutate_or_simulate(client, viewer_headers):
    """User with only customs_tariff.view must receive 403 Forbidden on mutations and simulation."""
    forbidden_mutations = [
        ("POST", "/api/v1/customs-tariff", {}),
        ("POST", "/api/v1/customs-tariff/fee-codes", {}),
        ("PUT", "/api/v1/customs-tariff/1", {}),
        ("DELETE", "/api/v1/customs-tariff/1", None),
        ("PATCH", "/api/v1/customs-tariff/1/restore", None),
        ("POST", "/api/v1/customs-tariff/hs/1001.99.00/verify", {}),
        ("POST", "/api/v1/customs-tariff/agreements", {}),
        ("POST", "/api/v1/customs-tariff/with-agreements", {}),
        ("POST", "/api/v1/customs-tariff/simulate-file/1", {}),
    ]

    for method, path, body in forbidden_mutations:
        res = client.request(method, path, json=body, headers=viewer_headers)
        assert res.status_code == 403, f"{method} {path} returned {res.status_code}, expected 403"


def test_officer_can_pass_permission_checks_on_mutating_and_simulate_routes(client, customs_officer_headers):
    """Customs officer holding customs_tariff.edit and customs_clearance.update passes auth/permission check."""
    # Simulation route: invalid/missing import_file_id gives 404 (not 403)
    res_sim = client.post("/api/v1/customs-tariff/simulate-file/99999", headers=customs_officer_headers)
    assert res_sim.status_code in (404, 422), f"Expected 404/422 but got {res_sim.status_code}"

    # Mutating route with invalid payload triggers schema validation 422 (auth passed)
    res_create = client.post("/api/v1/customs-tariff", json={}, headers=customs_officer_headers)
    assert res_create.status_code == 422

    res_fee = client.post("/api/v1/customs-tariff/fee-codes", json={}, headers=customs_officer_headers)
    assert res_fee.status_code == 422


def test_unauthorized_operator_blocked_from_all_customs_tariff_routes(client, operator_headers):
    """Operator lacking customs_tariff.view/edit and customs_clearance.update gets 403 on all routes."""
    endpoints = [
        ("GET", "/api/v1/customs-tariff"),
        ("GET", "/api/v1/customs-tariff/export-template"),
        ("GET", "/api/v1/customs-tariff/fee-codes"),
        ("POST", "/api/v1/customs-tariff"),
        ("PUT", "/api/v1/customs-tariff/1"),
        ("DELETE", "/api/v1/customs-tariff/1"),
        ("POST", "/api/v1/customs-tariff/simulate-file/1"),
    ]
    for method, path in endpoints:
        res = client.request(method, path, headers=operator_headers)
        assert res.status_code == 403, f"{method} {path} returned {res.status_code}, expected 403"


# ---------------------------------------------------------------------------
# Full route coverage & role matrix (BE67-T01)
# ---------------------------------------------------------------------------

from fastapi.routing import APIRoute  # noqa: E402
from utils.cache_manager import memory_cache  # noqa: E402

PREFIX = "/api/v1/customs-tariff"

# (method, route_template_without_prefix, sample_path_without_prefix, required_permission, authorized_non_auth_statuses)
ALL_CUSTOMS_TARIFF_ROUTES = [
    ("GET", "", "", "customs_tariff.view", (200,)),
    ("POST", "", "", "customs_tariff.edit", (200, 201, 400, 422)),
    ("GET", "/", "/", "customs_tariff.view", (200,)),
    ("POST", "/estimate", "/estimate", "customs_tariff.view", (404, 422)),
    ("POST", "/estimate-multi", "/estimate-multi", "customs_tariff.view", (404, 422)),
    ("POST", "/compare-nafeza", "/compare-nafeza", "customs_tariff.view", (404, 422)),
    ("GET", "/export-csv", "/export-csv", "customs_tariff.view", (200,)),
    ("GET", "/export-excel", "/export-excel", "customs_tariff.view", (200,)),
    ("GET", "/export-pdf", "/export-pdf", "customs_tariff.view", (200,)),
    ("GET", "/hs/{hs_code}", "/hs/0000.00.00", "customs_tariff.view", (200, 404)),
    ("GET", "/export-template", "/export-template", "customs_tariff.view", (200,)),
    ("GET", "/fee-codes", "/fee-codes", "customs_tariff.view", (200,)),
    ("POST", "/fee-codes", "/fee-codes", "customs_tariff.edit", (200, 201, 400, 422)),
    ("GET", "/trade-remedies", "/trade-remedies", "customs_tariff.view", (200,)),
    ("POST", "/trade-remedies", "/trade-remedies", "customs_tariff.edit", (200, 201, 400, 422)),
    ("PUT", "/trade-remedies/{measure_id}", "/trade-remedies/9999", "customs_tariff.edit", (404, 422)),
    ("DELETE", "/trade-remedies/{measure_id}", "/trade-remedies/9999", "customs_tariff.edit", (404,)),
    ("POST", "/trade-remedies/{measure_id}/restore", "/trade-remedies/9999/restore", "customs_tariff.edit", (404,)),
    ("GET", "/{tariff_id}", "/9999", "customs_tariff.view", (404,)),
    ("PUT", "/{tariff_id}", "/9999", "customs_tariff.edit", (404, 422)),
    ("DELETE", "/{tariff_id}", "/9999", "customs_tariff.edit", (404,)),
    ("PATCH", "/{tariff_id}/restore", "/9999/restore", "customs_tariff.edit", (404,)),
    ("POST", "/hs/{hs_code}/verify", "/hs/0000.00.00/verify", "customs_tariff.edit", (404, 422)),
    ("GET", "/hs/{hs_code}/agreements", "/hs/0000.00.00/agreements", "customs_tariff.view", (200,)),
    ("POST", "/agreements", "/agreements", "customs_tariff.edit", (400, 404, 422)),
    ("POST", "/upload-excel", "/upload-excel", "customs_tariff.edit", (200, 400, 422)),
    ("POST", "/parse-text", "/parse-text", "customs_tariff.view", (400, 422)),
    ("POST", "/with-agreements", "/with-agreements", "customs_tariff.edit", (400, 422)),
    ("POST", "/check-duty-for-origin", "/check-duty-for-origin", "customs_tariff.view", (404, 422)),
    ("GET", "/history/{hs_code}", "/history/0000.00.00", "customs_tariff.view", (200,)),
    ("POST", "/simulate-file/{import_file_id}", "/simulate-file/99999", "customs_clearance.update", (404, 422)),
]

# Roles under test and their relevant customs_tariff / simulate permissions (from seed_rbac.py)
ROLE_PERMISSION_MATRIX = {
    "AUDITOR_VIEWER": {"customs_tariff.view"},
    "LOGISTICS_OPERATOR": set(),
    "FINANCE_OFFICER": set(),
    "CUSTOMS_BROKER": {"customs_tariff.view", "customs_clearance.update"},
    "CUSTOMS_OFFICER": {"customs_tariff.view", "customs_tariff.edit", "customs_clearance.update"},
}


@pytest.fixture
def finance_headers(session_factory):
    return _create_user_header(session_factory, "tariff_finance", "FINANCE_OFFICER")


@pytest.fixture
def broker_headers(session_factory):
    return _create_user_header(session_factory, "tariff_broker", "CUSTOMS_BROKER")


@pytest.fixture(autouse=True)
def _clear_tariff_cache():
    memory_cache.clear_prefix("customs_tariff:")
    yield
    memory_cache.clear_prefix("customs_tariff:")


def _iter_dep_calls(dependant):
    call = getattr(dependant, "call", None)
    if call is not None:
        yield call
    for sub in getattr(dependant, "dependencies", []) or []:
        yield from _iter_dep_calls(sub)


def _extract_required_permissions(route: APIRoute) -> set:
    perms = set()
    for call in _iter_dep_calls(route.dependant):
        qualname = getattr(call, "__qualname__", "")
        if qualname.startswith("require_permission."):
            for cell in call.__closure__ or ():
                val = cell.cell_contents
                if isinstance(val, str) and "." in val:
                    perms.add(val)
    return perms


def test_route_matrix_covers_every_router_endpoint():
    """Guard against newly added or renamed routes escaping permission test coverage."""
    registered = set()
    for route in customs_tariff_router.routes:
        if isinstance(route, APIRoute):
            assert route.path.startswith(PREFIX), f"Unexpected prefix on {route.path}"
            rel_path = route.path[len(PREFIX):]
            for method in route.methods or ():
                if method not in ("HEAD", "OPTIONS"):
                    registered.add((method, rel_path))

    listed = {(m, tpl) for m, tpl, *_ in ALL_CUSTOMS_TARIFF_ROUTES}
    assert len(listed) == len(ALL_CUSTOMS_TARIFF_ROUTES), "Duplicate entry in ALL_CUSTOMS_TARIFF_ROUTES"
    assert registered == listed, f"Missing: {sorted(registered - listed)} | Extra: {sorted(listed - registered)}"


def test_every_route_declares_expected_permission_and_auth():
    """Static check: every route requires get_current_user and its exact permission code."""
    expected = {(m, tpl): perm for m, tpl, _sample, perm, _ok in ALL_CUSTOMS_TARIFF_ROUTES}
    for route in customs_tariff_router.routes:
        if not isinstance(route, APIRoute):
            continue
        rel_path = route.path[len(PREFIX):]
        calls = list(_iter_dep_calls(route.dependant))
        call_names = {getattr(c, "__name__", "") for c in calls}
        assert "get_current_user" in call_names, f"{route.methods} {rel_path} missing get_current_user"
        required_perms = _extract_required_permissions(route)
        for method in route.methods or ():
            if method in ("HEAD", "OPTIONS"):
                continue
            exp_perm = expected[(method, rel_path)]
            assert required_perms == {exp_perm}, (
                f"{method} {rel_path}: expected permission {{{exp_perm}}}, got {required_perms}"
            )


def test_static_routes_precede_dynamic_tariff_id():
    """Every static single-segment route must be registered before /{tariff_id}."""
    paths = [
        (next(iter(r.methods - {"HEAD", "OPTIONS"})), r.path[len(PREFIX):])
        for r in customs_tariff_router.routes
        if isinstance(r, APIRoute)
    ]
    dynamic_get_idx = paths.index(("GET", "/{tariff_id}"))
    static_single_segment_gets = [
        "/export-template",
        "/fee-codes",
        "/trade-remedies",
        "/export-csv",
        "/export-excel",
        "/export-pdf",
    ]
    for static_path in static_single_segment_gets:
        idx = paths.index(("GET", static_path))
        assert idx < dynamic_get_idx, (
            f"GET {static_path} (idx={idx}) must be declared before GET /{{tariff_id}} (idx={dynamic_get_idx})"
        )


def test_every_route_returns_401_without_token(client):
    """All 31 routes return 401 when unauthenticated and ALLOW_DEV_AUTH_BYPASS=False."""
    for method, _tpl, sample_path, _perm, _ok in ALL_CUSTOMS_TARIFF_ROUTES:
        res = client.request(method, PREFIX + sample_path)
        assert res.status_code == 401, f"{method} {PREFIX}{sample_path} returned {res.status_code}, expected 401"


def test_role_permission_matrix_across_all_routes(
    client,
    viewer_headers,
    operator_headers,
    finance_headers,
    broker_headers,
    customs_officer_headers,
):
    """Verify 403 vs allowed status across every route for all key roles."""
    role_headers = {
        "AUDITOR_VIEWER": viewer_headers,
        "LOGISTICS_OPERATOR": operator_headers,
        "FINANCE_OFFICER": finance_headers,
        "CUSTOMS_BROKER": broker_headers,
        "CUSTOMS_OFFICER": customs_officer_headers,
    }

    for role_code, granted in ROLE_PERMISSION_MATRIX.items():
        headers = role_headers[role_code]
        for method, tpl, sample_path, req_perm, ok_statuses in ALL_CUSTOMS_TARIFF_ROUTES:
            url = PREFIX + sample_path
            if method == "POST" and tpl == "/upload-excel":
                res = client.post(
                    url,
                    files={"file": ("tariffs.csv", b"hs_code,hs_description\n", "text/csv")},
                    headers=headers,
                )
            elif method in ("POST", "PUT", "PATCH"):
                res = client.request(method, url, json={}, headers=headers)
            else:
                res = client.request(method, url, headers=headers)

            if req_perm in granted:
                assert res.status_code not in (401, 403), (
                    f"[{role_code}] {method} {url} unexpectedly denied with {res.status_code}: {res.text[:200]}"
                )
                assert res.status_code in ok_statuses, (
                    f"[{role_code}] {method} {url} returned {res.status_code}, expected one of {ok_statuses}"
                )
            else:
                assert res.status_code == 403, (
                    f"[{role_code}] {method} {url} returned {res.status_code}, expected 403"
                )


def test_authorized_static_and_crud_smoke(client, viewer_headers, customs_officer_headers):
    """Verify valid responses (200) for static GET routes, exports, and tariff creation."""
    for path in ("/export-template", "/fee-codes", "/trade-remedies", "/export-csv", "/export-excel", "/export-pdf"):
        res = client.get(PREFIX + path, headers=viewer_headers)
        assert res.status_code == 200, f"GET {PREFIX}{path} returned {res.status_code}"

    # Create a tariff with CUSTOMS_OFFICER (customs_tariff.edit) -> 200
    payload = {
        "hs_code": "8501.10.00",
        "hs_description": "Electric motors of an output not exceeding 37.5 W",
        "customs_duty_rate": "5.00",
        "vat_rate": "14.00",
    }
    created = client.post(PREFIX, json=payload, headers=customs_officer_headers)
    assert created.status_code == 200, created.text
    tariff_id = created.json()["tariff_id"]

    # Viewer can read the created tariff, cannot update or delete it
    assert client.get(f"{PREFIX}/{tariff_id}", headers=viewer_headers).status_code == 200
    assert client.put(f"{PREFIX}/{tariff_id}", json={"vat_rate": "15.00"}, headers=viewer_headers).status_code == 403
    assert client.delete(f"{PREFIX}/{tariff_id}", headers=viewer_headers).status_code == 403

    # Officer can update, delete, and restore it
    v = created.json()["version"]
    upd = client.put(f"{PREFIX}/{tariff_id}", json={"vat_rate": "14.00", "version": v}, headers=customs_officer_headers)
    assert upd.status_code == 200
    dlt = client.delete(f"{PREFIX}/{tariff_id}", params={"version": upd.json()["version"]}, headers=customs_officer_headers)
    assert dlt.status_code == 200
    assert client.patch(f"{PREFIX}/{tariff_id}/restore", params={"version": dlt.json()["version"]}, headers=customs_officer_headers).status_code == 200

