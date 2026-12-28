"""
Route auth & RBAC coverage harness.

Every HTTP route of main.app must require a valid JWT, except the explicit PUBLIC_ROUTES allow-list below.
Additionally (RBAC-176, owner decision 2026-12-19), every non-public HTTP route — and especially every
write route (POST/PUT/PATCH/DELETE) — must enforce a real RBAC/permission dependency, unless explicitly
listed in AUTH_ONLY_ALLOWLIST with a non-empty written justification.

The checks run with ALLOW_DEV_AUTH_BYPASS forced to False so the desktop bypass cannot mask a missing
dependency.

(a) static: each non-public APIRoute has an auth callable somewhere in its dependency tree
    (route, router-level or include-level dependencies).
(b) HTTP: each non-public route, called with no headers and no body, answers 401.
    Routes that fail (a) are NOT executed (an unprotected route could have side effects); they are
    reported as failures instead.
(c) /docs, /redoc and /openapi.json are not served by default.
(d) RBAC inventory: every HTTP route (and specifically every write route) either enforces an RBAC
    dependency or appears in PUBLIC_ROUTE_JUSTIFICATIONS / AUTH_ONLY_ALLOWLIST with a written reason.

WebSocket routes are not APIRoutes: /api/v1/notifications/ws authenticates through its first frame and
is covered by test_notifications_ws_auth.py.
"""

import re
from typing import Dict, Iterable, Iterator, List, Optional, Set, Tuple

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import main
import modules.auth.permissions as auth_permissions


# (method, path) pairs reachable without a token: pre-login and liveness calls only.
PUBLIC_ROUTE_JUSTIFICATIONS: Dict[Tuple[str, str], str] = {
    ("GET", "/"): "Liveness/dashboard root page reachable before login.",
    ("GET", "/health"): "Server health probe reachable before login.",
    ("GET", "/api/v1/health"): "Versioned server health probe reachable before login.",
    ("GET", "/api/v1/system/version"): "App version metadata reachable before login.",
    ("GET", "/api/v1/system/version-check"): "Client version compatibility check reachable before login.",
    ("POST", "/api/v1/auth/login"): "Authentication endpoint; protected by rate limiter and credential verification.",
    ("POST", "/api/v1/auth/refresh"): "Refresh token rotation endpoint; verifies active refresh token hash.",
    # Logout accepts a valid active refresh_token in the body even after the short-lived access JWT
    # expires (while rejecting requests lacking both a valid JWT and a valid refresh_token with 401
    # inside AuthService.logout_session).
    ("POST", "/api/v1/auth/logout"): "Session logout; requires valid JWT or valid active refresh token in body.",
}
PUBLIC_ROUTES: Set[Tuple[str, str]] = set(PUBLIC_ROUTE_JUSTIFICATIONS.keys())

# Authenticated routes intentionally guarded by get_current_user only (no role/permission code).
# Any new route — especially a write route — MUST carry a permission dependency or be justified here.
AUTH_ONLY_ALLOWLIST: Dict[Tuple[str, str], str] = {
    # Self-service auth endpoints (exempt from forced password change)
    ("GET", "/api/v1/auth/me"): "Self-service: returns only the authenticated caller's own profile.",
    ("GET", "/api/v1/auth/me/permissions"): "Self-service: returns only the authenticated caller's effective permissions.",
    ("POST", "/api/v1/auth/me/change-password"): "Self-service write: caller changes only own password after verifying current password.",
    # Notifications (scoped to caller's role + ALL + legacy aliases for non-admin users)
    ("GET", "/api/v1/notifications"): "Role-scoped read: non-admins only receive ALL and their own role notifications.",
    ("GET", "/api/v1/notifications/paginated"): "Role-scoped read: non-admins only receive ALL and their own role notifications.",
    ("GET", "/api/v1/notifications/summary"): "Role-scoped read: counts only ALL and caller's own role notifications.",
    ("PATCH", "/api/v1/notifications/{notification_id}/read"): "Role-scoped write: non-admins get 403 for notifications targeting another role.",
    ("POST", "/api/v1/notifications/mark-all-read"): "Role-scoped write: non-admins update only ALL and their own role notifications.",
    # Desktop update / local metadata endpoints (read-only)
    ("GET", "/api/v1/app-update/check"): "Read-only desktop client update availability check for logged-in users.",
    ("GET", "/api/v1/app-update/status"): "Read-only desktop client update download/install status.",
    ("GET", "/api/v1/app-update/last-result"): "Read-only last update result; acknowledgement requires system.update.",
    ("GET", "/api/v1/production-sync/check-updates"): "Read-only local version metadata (no outbound request).",
    ("GET", "/api/v1/production-sync/check-update"): "Read-only local version metadata alias (no outbound request).",
    ("GET", "/api/v1/production-sync/installer-info"): "Read-only local installer manifest metadata.",
    ("GET", "/api/v1/smart-upload/modules"): "Read-only static SUPPORTED_MODULES metadata for UI initialization.",
    # Collaborative edit-lock endpoints scoped to the authenticated caller (admin force-unlock requires records.force_unlock).
    ("GET", "/api/v1/record-locks/status"): "Self-service lock status check; never leaks lock_token to non-owners.",
    ("POST", "/api/v1/record-locks/acquire"): "Self-service edit-lock acquire for the authenticated caller.",
    ("POST", "/api/v1/record-locks/heartbeat"): "Self-service edit-lock heartbeat requiring caller ownership + token.",
    ("POST", "/api/v1/record-locks/release"): "Self-service edit-lock release requiring caller ownership + token.",
}

AUTH_CALLABLE_NAMES = {
    "get_current_user",
    "require_admin",
    "require_manager_or_admin",
    "require_bank_link_actor",
    "require_lock_declaration_actor",
    "require_finance_adjustment_approver",
    "require_gm_adjustment_approver",
    "require_any_adjustment_approver",
}

RBAC_CALLABLE_NAMES = {
    "require_admin",
    "require_manager_or_admin",
    "require_bank_link_actor",
    "require_lock_declaration_actor",
    "require_finance_adjustment_approver",
    "require_gm_adjustment_approver",
    "require_any_adjustment_approver",
}

RBAC_QUALNAME_PREFIXES = (
    "require_permission.",
    "require_any_permission.",
    "require_all_permissions.",
)

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SKIPPED_METHODS = {"HEAD", "OPTIONS"}


def _is_rbac_callable(call: object) -> bool:
    if call is None:
        return False
    name = getattr(call, "__name__", "")
    qualname = getattr(call, "__qualname__", "")
    return name in RBAC_CALLABLE_NAMES or qualname.startswith(RBAC_QUALNAME_PREFIXES)


def _is_auth_callable(call: object) -> bool:
    if call is None:
        return False
    name = getattr(call, "__name__", "")
    return name in AUTH_CALLABLE_NAMES or _is_rbac_callable(call)


def _dependant_matches(dependant: object, predicate) -> bool:
    if predicate(getattr(dependant, "call", None)):
        return True
    return any(_dependant_matches(sub, predicate) for sub in getattr(dependant, "dependencies", []) or [])


def _depends_list_matches(depends_list: Optional[Iterable[object]], predicate) -> bool:
    return any(predicate(getattr(d, "dependency", None)) for d in depends_list or [])


def _walk(
    routes: Iterable[object],
    prefix: str = "",
    inherited_auth: bool = False,
    inherited_rbac: bool = False,
) -> Iterator[Tuple[APIRoute, str, bool, bool]]:
    """Yields (route, full_path, protected, rbac_protected) for every APIRoute, recursing into _IncludedRouter."""
    for route in routes:
        if type(route).__name__ == "_IncludedRouter":
            ctx = route.include_context
            yield from _walk(
                ctx.included_router.routes,
                prefix + (ctx.prefix or ""),
                inherited_auth or _depends_list_matches(ctx.dependencies, _is_auth_callable),
                inherited_rbac or _depends_list_matches(ctx.dependencies, _is_rbac_callable),
            )
        elif isinstance(route, APIRoute):
            protected = inherited_auth or _dependant_matches(route.dependant, _is_auth_callable)
            rbac_protected = inherited_rbac or _dependant_matches(route.dependant, _is_rbac_callable)
            yield route, prefix + route.path, protected, rbac_protected


def _all_endpoints() -> List[Tuple[str, str, str, bool, bool]]:
    """(method, path, module, protected, rbac_protected) for every HTTP endpoint of main.app."""
    rows = []
    for route, path, protected, rbac_protected in _walk(main.app.routes):
        module = getattr(route.endpoint, "__module__", "?")
        for method in sorted(route.methods or []):
            if method in SKIPPED_METHODS:
                continue
            rows.append((method, path, module, protected, rbac_protected))
    return rows


def _concrete_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.fixture
def strict_auth(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    yield


def test_public_allow_list_routes_exist():
    """Every allow-listed public route is still served (catches typos in PUBLIC_ROUTES)."""
    endpoints = _all_endpoints()
    # Guard against a walker regression silently yielding nothing (e.g. a FastAPI routing change).
    assert len(endpoints) > 100, f"route walker found only {len(endpoints)} endpoints"
    served = {(m, p) for m, p, _mod, _prot, _rbac in endpoints}
    missing = sorted(PUBLIC_ROUTES - served)
    assert not missing, f"Allow-listed routes not found in main.app: {missing}"


def test_auth_only_allowlist_routes_exist_and_are_justified():
    """Every AUTH_ONLY_ALLOWLIST and PUBLIC_ROUTE_JUSTIFICATIONS entry exists and has a written reason."""
    endpoints = _all_endpoints()
    served = {(m, p) for m, p, _mod, _prot, _rbac in endpoints}
    missing = sorted(set(AUTH_ONLY_ALLOWLIST.keys()) - served)
    assert not missing, f"AUTH_ONLY_ALLOWLIST entries not found in main.app: {missing}"

    empty_reasons = [
        f"{m} {p}"
        for tbl in (PUBLIC_ROUTE_JUSTIFICATIONS, AUTH_ONLY_ALLOWLIST)
        for (m, p), reason in tbl.items()
        if not reason or not reason.strip()
    ]
    assert not empty_reasons, f"Allow-listed routes missing written justification: {empty_reasons}"


def test_every_non_public_route_declares_auth_dependency(strict_auth):
    """(a) static check over the dependency trees."""
    open_routes = sorted(
        f"{module}: {method} {path}"
        for method, path, module, protected, _rbac in _all_endpoints()
        if (method, path) not in PUBLIC_ROUTES and not protected
    )
    assert not open_routes, (
        f"{len(open_routes)} route(s) without an auth dependency:\n" + "\n".join(open_routes)
    )


def test_every_non_allowlisted_route_has_rbac_dependency(strict_auth):
    """(d) static RBAC inventory guard: no route may rely on bare get_current_user unless allow-listed."""
    unprotected = sorted(
        f"{module}: {method} {path}"
        for method, path, module, _protected, rbac_protected in _all_endpoints()
        if (method, path) not in PUBLIC_ROUTES
        and (method, path) not in AUTH_ONLY_ALLOWLIST
        and not rbac_protected
    )
    assert not unprotected, (
        f"{len(unprotected)} route(s) lack an RBAC/permission dependency (add require_permission or justify in AUTH_ONLY_ALLOWLIST):\n"
        + "\n".join(unprotected)
    )


def test_every_write_route_is_rbac_protected_or_justified(strict_auth):
    """(d-write) explicit write-route inventory guard (POST/PUT/PATCH/DELETE)."""
    unprotected_writes = sorted(
        f"{module}: {method} {path}"
        for method, path, module, _protected, rbac_protected in _all_endpoints()
        if method in WRITE_METHODS
        and (method, path) not in PUBLIC_ROUTES
        and (method, path) not in AUTH_ONLY_ALLOWLIST
        and not rbac_protected
    )
    assert not unprotected_writes, (
        f"{len(unprotected_writes)} WRITE route(s) without RBAC protection or written justification:\n"
        + "\n".join(unprotected_writes)
    )


def test_every_non_public_route_returns_401_without_token(strict_auth):
    """(b) runtime check: no headers, no body -> 401."""
    client = TestClient(main.app, raise_server_exceptions=False)
    failures = []
    for method, path, module, protected, _rbac in _all_endpoints():
        if (method, path) in PUBLIC_ROUTES:
            continue
        if not protected:
            failures.append(f"{module}: {method} {path} -> not requested (no auth dependency)")
            continue
        response = client.request(method, _concrete_path(path))
        if response.status_code != 401:
            failures.append(f"{module}: {method} {path} -> {response.status_code}")
    assert not failures, f"{len(failures)} route(s) not returning 401:\n" + "\n".join(sorted(failures))


def test_public_routes_answer_without_token(strict_auth):
    """The liveness / version endpoints stay reachable before login."""
    client = TestClient(main.app, raise_server_exceptions=False)
    # /health is left out on purpose: it opens the hard-coded sorour_logistics.db in the working directory.
    for path in ("/", "/api/v1/system/version", "/api/v1/system/version-check"):
        response = client.get(path)
        assert response.status_code == 200, f"{path} -> {response.status_code}"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_disabled_by_default(path):
    """(c) interactive docs are off unless ENABLE_API_DOCS is set."""
    client = TestClient(main.app, raise_server_exceptions=False)
    assert client.get(path).status_code == 404
