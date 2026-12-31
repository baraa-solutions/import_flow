"""Centralized edit-lock enforcement guard for all mutating API routes.

Provides a single Starlette/FastAPI ASGI middleware (`EditLockEnforcementMiddleware`)
that intercepts every `PUT`, `PATCH`, and `DELETE` request on non-exempt routes,
resolves the primary `(entity_type, entity_id)` lock target from the matched
FastAPI/Starlette route template and `path_params`, and delegates validation to
`assert_edit_lock_valid(..., require_lock=None)`.

Design guarantees:
- Zero copy-paste decorators across routers; one centralized middleware protects all routes.
- Matches routes using FastAPI/Starlette's own `.matches(scope)` semantics (handles both
  `APIRoute` and FastAPI `_IncludedRouter` effective route contexts).
- Honors `app.dependency_overrides.get(get_db)` so tests with isolated DB sessions work
  identically to production.
- Resolves authenticated callers strictly via Bearer JWT (`resolve_user`); missing or
  invalid credentials pass straight through so FastAPI's own auth dependency returns
  `401`/`403` unchanged.
- Returns JSON `423 Locked` with the canonical `detail` payload on lock conflicts.
- Never leaks internal/database exceptions in HTTP responses.
"""

from __future__ import annotations

import inspect
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.routing import Match

from database import database as _database
from modules.auth.permissions import resolve_user

from .service import EDIT_LOCK_HEADER, assert_edit_lock_valid

logger = logging.getLogger(__name__)

MUTATING_HTTP_METHODS = frozenset({"PUT", "PATCH", "DELETE"})

_PARAM_SEGMENT_RE = re.compile(r"^\{([^}]+)\}$")
_ENTITY_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9_.:-]{0,99}$")

# Explicit exemptions ONLY for genuinely non-record endpoints.
# Every entry MUST match a real mounted PUT/PATCH/DELETE route (enforced by tests).
EXEMPT_NON_RECORD_ROUTES: Dict[Tuple[str, str], str] = {
    ("PATCH", "/api/v1/auth/users/{user_id}"): (
        "Auth/RBAC user account administration endpoint (not a collaborative business record)."
    ),
    ("PATCH", "/api/v1/auth/users/{user_id}/toggle-status"): (
        "Auth/RBAC user activation toggle (administrative security action)."
    ),
    ("PUT", "/api/v1/auth/users/{user_id}/permissions"): (
        "Auth/RBAC permission grant override update (administrative security action)."
    ),
    ("PATCH", "/api/v1/notifications/{notification_id}/read"): (
        "Per-user notification read-state acknowledgment (not a shared editable record)."
    ),
    ("DELETE", "/api/v1/expense-catalog/broker-mappings/forget"): (
        "Broker OCR recognition memory utility keyed by query params with no DB entity ID."
    ),
    ("PUT", "/api/v1/financial-approval/settings/variance-threshold"): (
        "Global admin-only singleton configuration setting with no record ID."
    ),
}

# Optional explicit overrides mapping normalized route path template -> (entity_type, id_param_name).
# Use only when the default rule (static segments before the first `{param}`) does not match
# the canonical lock entity key.
RECORD_LOCK_PATH_OVERRIDES: Dict[str, Tuple[str, str]] = {
    # Canonical DB entity names for P0 routers & sub-resources (Batch D).
    "/api/v1/customs-clearance/{record_id}": ("customs_clearance_records", "record_id"),
    "/api/v1/customs-clearance/{record_id}/restore": ("customs_clearance_records", "record_id"),
    "/api/v1/customs-clearance/invoices/{invoice_id}": ("clearance_expense_invoices", "invoice_id"),
    "/api/v1/customs-clearance/followup-logs/{log_id}/complete": ("clearance_followup_logs", "log_id"),
    "/api/v1/import-documentation/acid-sessions/{acid_id}": ("acid_registration_sessions", "acid_id"),
    "/api/v1/import-documentation/acid-sessions/{acid_id}/restore": ("acid_registration_sessions", "acid_id"),
    "/api/v1/import-documentation/banking-documents/{bank_doc_id}": ("banking_document_sessions", "bank_doc_id"),
    "/api/v1/import-documentation/po-reconciliation/sessions/{session_id}": ("po_packing_reconciliation_sessions", "session_id"),
    "/api/v1/import-documentation/draft-bl/{review_id}": ("draft_bl_review_sessions", "review_id"),
    "/api/v1/import-documentation/draft-bl/{review_id}/checklist": ("draft_bl_review_sessions", "review_id"),
    "/api/v1/import-documentation/coo/{review_id}": ("certificate_of_origin_review_sessions", "review_id"),
    "/api/v1/import-documentation/coo/items/{review_id}": ("certificate_of_origin_review_sessions", "review_id"),
    "/api/v1/import-documentation/coo/items/{review_id}/{item_id}": ("coo_certificate_items", "item_id"),
    "/api/v1/import-documentation/inspection/{review_id}": ("inspection_certificate_review_sessions", "review_id"),
    "/api/v1/import-documentation/readiness-clearance/waivers/{waiver_id}": ("document_readiness_waivers", "waiver_id"),
    "/api/v1/bank-form4/{form4_id}": ("bank_form4_records", "form4_id"),
    "/api/v1/bank-form4/exemption-rules/{rule_id}": ("form4_exemption_rules", "rule_id"),
    "/api/v1/bank-form4/bank-holidays/{holiday_id}": ("cairo_bank_holidays", "holiday_id"),
    "/api/v1/logistics-invoices/{id}": ("logistics_service_invoices", "id"),
    "/api/v1/logistics-invoices/insurance/policies/{id}/claim-status": ("insurance_policies", "id"),
    "/api/v1/file-closure/{closure_id}": ("file_closure_records", "closure_id"),
    "/api/v1/file-closure/{closure_id}/restore": ("file_closure_records", "closure_id"),
    "/api/v1/financial-settlement/{settlement_id}": ("financial_settlement_records", "settlement_id"),
    "/api/v1/financial-settlement/{settlement_id}/restore": ("financial_settlement_records", "settlement_id"),
}


def normalize_route_path(path: str) -> str:
    """Normalize a URL path by stripping trailing slashes (preserving root `/`)."""
    cleaned = (path or "").strip()
    if not cleaned:
        return "/"
    normalized = cleaned.rstrip("/")
    return normalized if normalized else "/"


def iter_mutating_routes(routes: Iterable[Any]) -> List[Tuple[str, str, Any]]:
    """Flatten all PUT/PATCH/DELETE routes from FastAPI `app.routes`.

    Supports standard `APIRoute` entries, FastAPI `_IncludedRouter` instances
    (via `effective_route_contexts()`), and nested route containers.
    """
    flattened: List[Tuple[str, str, Any]] = []

    def _walk(route_iterable: Iterable[Any]) -> None:
        for route in route_iterable:
            if isinstance(route, APIRoute):
                norm_path = normalize_route_path(route.path)
                for method in sorted(m.upper() for m in (route.methods or ())):
                    if method in MUTATING_HTTP_METHODS:
                        flattened.append((method, norm_path, route))
            elif hasattr(route, "effective_route_contexts"):
                for ctx in route.effective_route_contexts():
                    ctx_path = getattr(ctx, "path", None)
                    ctx_methods = getattr(ctx, "methods", None) or ()
                    if not ctx_path:
                        continue
                    norm_path = normalize_route_path(ctx_path)
                    for method in sorted(m.upper() for m in ctx_methods):
                        if method in MUTATING_HTTP_METHODS:
                            flattened.append((method, norm_path, ctx))
            elif hasattr(route, "routes"):
                _walk(route.routes)

    _walk(routes)
    return flattened


def resolve_lock_rule(method: str, path_template: str) -> Optional[Tuple[str, str]]:
    """Resolve `(entity_type, id_param_name)` for a mutating route template.

    Returns `None` if the route is explicitly exempt or has no derivable record target.
    """
    upper_method = (method or "").upper()
    norm_path = normalize_route_path(path_template)

    if (upper_method, norm_path) in EXEMPT_NON_RECORD_ROUTES:
        return None

    override = RECORD_LOCK_PATH_OVERRIDES.get(norm_path)
    if override is not None:
        return override

    stripped = norm_path
    if stripped.startswith("/api/v1/"):
        stripped = stripped[len("/api/v1/"):]
    elif stripped.startswith("/api/"):
        stripped = stripped[len("/api/"):]
    else:
        stripped = stripped.lstrip("/")

    segments = [seg for seg in stripped.split("/") if seg]
    first_param_idx: Optional[int] = None
    id_param_name: Optional[str] = None
    for idx, seg in enumerate(segments):
        match = _PARAM_SEGMENT_RE.match(seg)
        if match:
            first_param_idx = idx
            id_param_name = match.group(1).split(":", 1)[0].strip()
            break

    if first_param_idx is None or first_param_idx == 0 or not id_param_name:
        return None

    entity_type = "_".join(segments[:first_param_idx]).replace("-", "_").lower()
    if not entity_type or len(entity_type) > 100 or not _ENTITY_TYPE_RE.match(entity_type):
        return None

    return entity_type, id_param_name


def derive_lock_target(
    method: str,
    path_template: str,
    path_params: Dict[str, Any],
) -> Optional[Tuple[str, str]]:
    """Resolve concrete `(entity_type, entity_id)` for a matched HTTP request."""
    rule = resolve_lock_rule(method, path_template)
    if rule is None:
        return None

    entity_type, id_param_name = rule
    raw_id = (path_params or {}).get(id_param_name)
    if raw_id is None:
        return None
    entity_id = str(raw_id).strip()
    if not entity_id:
        return None
    return entity_type, entity_id


def _get_header(scope: Dict[str, Any], name: str) -> Optional[str]:
    target = name.lower().encode("latin-1")
    for raw_key, raw_val in scope.get("headers") or ():
        if raw_key.lower() == target:
            try:
                return raw_val.decode("latin-1")
            except UnicodeDecodeError:
                return None
    return None


def _is_bearer_header(authorization: Optional[str]) -> bool:
    if not authorization:
        return False
    parts = authorization.split()
    return len(parts) == 2 and parts[0].lower() == "bearer" and bool(parts[1])


class EditLockEnforcementMiddleware:
    """Centralized ASGI middleware enforcing pessimistic edit locks on mutating routes."""

    def __init__(self, app: Any, fastapi_app: Optional[Any] = None):
        self.app = app
        self.fastapi_app = fastapi_app
        self._cached_route_count: int = -1
        self._cached_mutating_routes: List[Tuple[str, str, Any]] = []

    def _get_mutating_routes(self) -> List[Tuple[str, str, Any]]:
        target_app = self.fastapi_app
        if target_app is None:
            return []
        routes = target_app.router.routes
        route_count = len(routes)
        if route_count != self._cached_route_count:
            self._cached_mutating_routes = iter_mutating_routes(routes)
            self._cached_route_count = route_count
        return self._cached_mutating_routes

    def _match_route(
        self,
        method: str,
        raw_path: str,
    ) -> Optional[Tuple[str, Dict[str, Any]]]:
        norm_path = normalize_route_path(raw_path)
        candidates = [raw_path] if raw_path == norm_path else [raw_path, norm_path]
        mutating_routes = self._get_mutating_routes()

        for path_candidate in candidates:
            probe_scope = {"type": "http", "method": method, "path": path_candidate}
            for route_method, route_path, route_obj in mutating_routes:
                if route_method != method:
                    continue
                match, child_scope = route_obj.matches(probe_scope)
                if match == Match.FULL:
                    return route_path, dict(child_scope.get("path_params") or {})
        return None

    async def _open_db(self) -> Tuple[Any, Optional[Any], bool]:
        """Open a DB session honoring `app.dependency_overrides.get(get_db)`."""
        target_app = self.fastapi_app
        db_override = (
            target_app.dependency_overrides.get(_database.get_db)
            if target_app is not None
            else None
        )
        if db_override is not None:
            candidate = db_override()
            if inspect.isasyncgen(candidate):
                db = await candidate.__anext__()
                return db, candidate, True
            if inspect.isgenerator(candidate):
                db = next(candidate)
                return db, candidate, False
            return candidate, None, False
        return _database.SessionLocal(), None, False

    async def _close_db(self, db: Any, gen: Optional[Any], is_async_gen: bool) -> None:
        try:
            if gen is not None:
                if is_async_gen:
                    await gen.aclose()
                else:
                    gen.close()
            elif db is not None:
                db.close()
        except Exception:
            logger.debug("Edit lock guard failed to close DB session cleanly", exc_info=True)

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = (scope.get("method") or "").upper()
        if method not in MUTATING_HTTP_METHODS:
            await self.app(scope, receive, send)
            return

        matched = self._match_route(method, scope.get("path") or "/")
        if matched is None:
            await self.app(scope, receive, send)
            return

        route_path, path_params = matched
        if (method, route_path) in EXEMPT_NON_RECORD_ROUTES:
            await self.app(scope, receive, send)
            return

        target = derive_lock_target(method, route_path, path_params)
        if target is None:
            logger.error(
                "Edit lock guard could not derive target for non-exempt route %s %s",
                method,
                route_path,
            )
            await self.app(scope, receive, send)
            return

        authorization = _get_header(scope, "authorization")
        if not _is_bearer_header(authorization):
            # Missing or non-Bearer header: let FastAPI's own auth dependency return 401/403.
            await self.app(scope, receive, send)
            return

        lock_token = _get_header(scope, EDIT_LOCK_HEADER)
        entity_type, entity_id = target

        db = None
        gen = None
        is_async_gen = False
        locked_response: Optional[JSONResponse] = None
        unavailable_response: Optional[JSONResponse] = None

        try:
            db, gen, is_async_gen = await self._open_db()
            try:
                user = resolve_user(db, authorization=authorization)
            except HTTPException:
                # Invalid/expired/revoked/deactivated JWT: let FastAPI return the exact 401/403.
                user = None

            if user is not None:
                try:
                    assert_edit_lock_valid(
                        db,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        user=user,
                        lock_token=lock_token,
                        require_lock=None,
                    )
                except HTTPException as exc:
                    if exc.status_code == 423:
                        locked_response = JSONResponse(
                            status_code=423,
                            content={"detail": exc.detail},
                        )
                    else:
                        logger.warning(
                            "Edit lock guard skipped non-423 HTTPException (%s) on %s %s",
                            exc.status_code,
                            method,
                            route_path,
                        )
        except Exception:
            logger.error(
                "Unexpected error in edit lock guard for %s %s",
                method,
                route_path,
                exc_info=True,
            )
            unavailable_response = JSONResponse(
                status_code=503,
                content={
                    "detail": {
                        "code": "LOCK_SERVICE_UNAVAILABLE",
                        "message": "تعذّر التحقق من حالة قفل التعديل حالياً. يرجى المحاولة مرة أخرى.",
                        "message_en": "Unable to verify edit lock status right now. Please try again.",
                    }
                },
            )
        finally:
            if db is not None or gen is not None:
                await self._close_db(db, gen, is_async_gen)

        if locked_response is not None:
            await locked_response(scope, receive, send)
            return
        if unavailable_response is not None:
            await unavailable_response(scope, receive, send)
            return

        await self.app(scope, receive, send)
