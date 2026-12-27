"""
W2.8 (G-33..G-35) RBAC tests:
- Every endpoint in modules.warehouse_receiving.router enforces authentication (401)
  and exact RBAC permissions (403 without permission; authorized 200/201/204 for
  WAREHOUSE_KEEPER; read-only GET allowed / write+validate-dispatch blocked for AUDITOR_VIEWER).
- CUSTOMS_BROKER and WAREHOUSE_KEEPER system roles exist in ROLES_CONFIG, use only
  catalogued permissions, and obey least privilege on API calls.
- Pre-existing DB users lose zero existing permissions across seed_rbac() upgrades,
  and re-running seed_rbac() is strictly idempotent ((0, 0, 0)).
"""

import importlib
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401  registers every SQLAlchemy model in Base.metadata
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import get_user_effective_permissions, invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import PERMISSIONS_CATALOG, ROLES_CONFIG, seed_rbac
from modules.import_files.model import ImportFile
from modules.users.model import Permission, Role, RolePermission, User, UserPermission

# (method, route_template, sample_path_fmt, required_permission) for EVERY route in warehouse_receiving/router.py
WAREHOUSE_ROUTES = [
    ("GET", "/api/v1/warehouse-receiving/paginated", "/api/v1/warehouse-receiving/paginated", "warehouse_receiving.view"),
    ("GET", "/api/v1/warehouse-receiving", "/api/v1/warehouse-receiving", "warehouse_receiving.view"),
    ("POST", "/api/v1/warehouse-receiving", "/api/v1/warehouse-receiving", "warehouse_receiving.receive"),
    ("GET", "/api/v1/warehouse-receiving/by-file/{import_file_id}", "/api/v1/warehouse-receiving/by-file/{file_id}", "warehouse_receiving.view"),
    ("GET", "/api/v1/warehouse-receiving/{record_id}", "/api/v1/warehouse-receiving/{record_id}", "warehouse_receiving.view"),
    ("PUT", "/api/v1/warehouse-receiving/{record_id}", "/api/v1/warehouse-receiving/{record_id}", "warehouse_receiving.receive"),
    ("POST", "/api/v1/warehouse-receiving/{record_id}/report-discrepancy", "/api/v1/warehouse-receiving/{record_id}/report-discrepancy", "warehouse_receiving.receive"),
    ("POST", "/api/v1/warehouse-receiving/{record_id}/inspection-protocol", "/api/v1/warehouse-receiving/{record_id}/inspection-protocol", "warehouse_receiving.receive"),
    ("GET", "/api/v1/warehouse-receiving/{record_id}/inspection-protocol", "/api/v1/warehouse-receiving/{record_id}/inspection-protocol", "warehouse_receiving.view"),
    ("POST", "/api/v1/warehouse-receiving/{record_id}/validate-dispatch", "/api/v1/warehouse-receiving/{record_id}/validate-dispatch", "warehouse_receiving.receive"),
    ("DELETE", "/api/v1/warehouse-receiving/{record_id}", "/api/v1/warehouse-receiving/{record_id}", "warehouse_receiving.receive"),
    ("PATCH", "/api/v1/warehouse-receiving/{record_id}/restore", "/api/v1/warehouse-receiving/{record_id}/restore", "warehouse_receiving.receive"),
]


def _extract_permission_codes(dependant) -> set[str]:
    codes: set[str] = set()
    call = getattr(dependant, "call", None)
    qualname = getattr(call, "__qualname__", "") if call else ""
    if qualname.startswith("require_permission.") and call.__closure__:
        for cell in call.__closure__:
            if isinstance(cell.cell_contents, str):
                codes.add(cell.cell_contents)
    for sub in getattr(dependant, "dependencies", []) or []:
        codes |= _extract_permission_codes(sub)
    return codes


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    seed_rbac(session)
    imp = ImportFile(
        import_file_code="IMP-W28-001",
        company_name="Sorour Import Co",
        supplier_name="Bologna Engineering",
        is_customs_released=True,
        customs_release_permit_no="REL-W28-001",
    )
    session.add(imp)
    session.commit()
    session.refresh(imp)
    invalidate_permission_cache()
    try:
        yield session, imp.import_file_id
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch):
    session, _ = db_session
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield session
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _make_user_headers(db, username: str, role_code: str) -> dict[str, str]:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username.replace("_", " ").title(),
        hashed_password=hash_password("StrongPass123!"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
        must_change_password=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def _grn_payload(import_file_id: int) -> dict:
    return {
        "import_file_id": import_file_id,
        "warehouse_name": "10th of Ramadan Main Warehouse",
        "seal_number": "SEAL-W28-01",
        "seal_intact": True,
        "grn_items": [
            {
                "item_code": "SKU-W28-01",
                "item_name": "Hydraulic Pump",
                "invoiced_qty": 10,
                "accepted_qty": 10,
                "shortage_qty": 0,
                "damaged_qty": 0,
                "quarantine_flag": False,
            }
        ],
    }


def _sample_body(method: str, path_tpl: str, import_file_id: int) -> dict | None:
    if path_tpl == "/api/v1/warehouse-receiving":
        return _grn_payload(import_file_id) if method == "POST" else None
    if path_tpl == "/api/v1/warehouse-receiving/{record_id}" and method == "PUT":
        return {"warehouse_name": "Alexandria Bonded Warehouse"}
    if path_tpl.endswith("/report-discrepancy"):
        return {
            "discrepancy_type": "Shortage",
            "discrepancy_notes": "1 carton short",
            "quarantine_zone_assigned": False,
        }
    if path_tpl.endswith("/inspection-protocol") and method == "POST":
        return {
            "inspection_committee": "W28 Inspection Committee",
            "inspection_verdict": "ACCEPTED_FULL",
            "discrepancy_type": "None",
        }
    return None


def test_warehouse_receiving_router_matches_matrix():
    """Guard against unannotated or new warehouse_receiving routes escaping the RBAC test matrix."""
    mod = importlib.import_module("modules.warehouse_receiving.router")
    actual = {}
    for route in mod.router.routes:
        if not isinstance(route, APIRoute):
            continue
        perms = _extract_permission_codes(route.dependant)
        assert len(perms) == 1, f"Route {sorted(route.methods)} {route.path} must declare 1 permission, got {perms}"
        perm = next(iter(perms))
        for method in route.methods:
            actual[(method, route.path)] = perm

    expected = {(method, tpl): perm for method, tpl, _, perm in WAREHOUSE_ROUTES}
    assert len(actual) == 12
    assert actual == expected


@pytest.mark.parametrize("method,path_tpl,path_fmt,perm", WAREHOUSE_ROUTES)
def test_warehouse_receiving_requires_authentication_401(client, db_session, method, path_tpl, path_fmt, perm):
    _, import_file_id = db_session
    path = path_fmt.format(file_id=import_file_id, record_id=1)
    body = _sample_body(method, path_tpl, import_file_id)
    res = client.request(method, path, json=body)
    assert res.status_code == 401, f"Expected 401 for {method} {path}, got {res.status_code}: {res.text}"


@pytest.mark.parametrize("method,path_tpl,path_fmt,perm", WAREHOUSE_ROUTES)
@pytest.mark.parametrize("role_code", ["CUSTOMS_BROKER", "FINANCE_OFFICER"])
def test_warehouse_receiving_forbids_unrelated_roles_403(
    client, db_session, method, path_tpl, path_fmt, perm, role_code
):
    session, import_file_id = db_session
    headers = _make_user_headers(session, f"user_{role_code.lower()}", role_code)
    path = path_fmt.format(file_id=import_file_id, record_id=1)
    body = _sample_body(method, path_tpl, import_file_id)
    res = client.request(method, path, headers=headers, json=body)
    assert res.status_code == 403, f"Expected 403 for {role_code} on {method} {path}, got {res.status_code}"


@pytest.mark.parametrize("method,path_tpl,path_fmt,perm", WAREHOUSE_ROUTES)
def test_warehouse_receiving_auditor_read_only_matrix(client, db_session, method, path_tpl, path_fmt, perm):
    """AUDITOR_VIEWER can call GET endpoints, but is denied (403) on all receive/mutation routes including validate-dispatch."""
    session, import_file_id = db_session
    keeper = _make_user_headers(session, "wh_seed", "WAREHOUSE_KEEPER")
    created = client.post("/api/v1/warehouse-receiving", headers=keeper, json=_grn_payload(import_file_id))
    assert created.status_code == 201, created.text
    record_id = created.json()["receiving_id"]

    auditor = _make_user_headers(session, "auditor_wh", "AUDITOR_VIEWER")
    path = path_fmt.format(file_id=import_file_id, record_id=record_id)
    body = _sample_body(method, path_tpl, import_file_id)
    res = client.request(method, path, headers=auditor, json=body)
    if perm == "warehouse_receiving.view":
        assert res.status_code == 200, f"Expected 200 for AUDITOR_VIEWER on {method} {path}, got {res.status_code}: {res.text}"
    else:
        assert res.status_code == 403, f"Expected 403 for AUDITOR_VIEWER on {method} {path}, got {res.status_code}: {res.text}"


def test_warehouse_keeper_authorized_lifecycle_across_all_routes(client, db_session):
    """WAREHOUSE_KEEPER executes every single warehouse_receiving endpoint (including validate-dispatch, delete, restore) cleanly."""
    session, import_file_id = db_session
    keeper = _make_user_headers(session, "keeper_full", "WAREHOUSE_KEEPER")

    created = client.post("/api/v1/warehouse-receiving", headers=keeper, json=_grn_payload(import_file_id))
    assert created.status_code == 201, created.text
    record_id = created.json()["receiving_id"]

    assert client.get("/api/v1/warehouse-receiving/paginated", headers=keeper).status_code == 200
    assert client.get("/api/v1/warehouse-receiving", headers=keeper).status_code == 200
    assert client.get(f"/api/v1/warehouse-receiving/by-file/{import_file_id}", headers=keeper).status_code == 200
    assert client.get(f"/api/v1/warehouse-receiving/{record_id}", headers=keeper).status_code == 200

    assert (
        client.put(
            f"/api/v1/warehouse-receiving/{record_id}",
            headers=keeper,
            json={"warehouse_name": "Updated Port Warehouse"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/warehouse-receiving/{record_id}/report-discrepancy",
            headers=keeper,
            json={"discrepancy_type": "Shortage", "discrepancy_notes": "Checked box #2"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/warehouse-receiving/{record_id}/inspection-protocol",
            headers=keeper,
            json={"inspection_committee": "QA-WH", "inspection_verdict": "ACCEPTED_FULL", "discrepancy_type": "None"},
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/warehouse-receiving/{record_id}/inspection-protocol", headers=keeper).status_code == 200
    assert client.post(f"/api/v1/warehouse-receiving/{record_id}/validate-dispatch", headers=keeper).status_code == 200

    # Delete & Restore on a fresh GRN (approved/dispatched GRNs intentionally block deletion with 409)
    imp2 = ImportFile(
        import_file_code="IMP-W28-002",
        company_name="Sorour Import Co",
        supplier_name="Bologna Engineering",
        is_customs_released=True,
        customs_release_permit_no="REL-W28-002",
    )
    session.add(imp2)
    session.commit()
    session.refresh(imp2)
    created2 = client.post("/api/v1/warehouse-receiving", headers=keeper, json=_grn_payload(imp2.import_file_id))
    assert created2.status_code == 201, created2.text
    record_id2 = created2.json()["receiving_id"]
    assert client.delete(f"/api/v1/warehouse-receiving/{record_id2}", headers=keeper).status_code == 204
    assert client.patch(f"/api/v1/warehouse-receiving/{record_id2}/restore", headers=keeper).status_code == 200


def test_new_roles_catalog_and_least_privilege_api_boundaries(client, db_session):
    session, import_file_id = db_session
    catalog_codes = {item["code"] for item in PERMISSIONS_CATALOG}
    role_map = {r["code"]: r for r in ROLES_CONFIG}

    assert "CUSTOMS_BROKER" in role_map
    assert "WAREHOUSE_KEEPER" in role_map
    for code in ("CUSTOMS_BROKER", "WAREHOUSE_KEEPER"):
        perms = set(role_map[code]["permissions"])
        assert perms <= catalog_codes
        assert not (perms & {"users.view", "users.manage", "audit_logs.view", "financial_approval.approve"})

    broker = _make_user_headers(session, "broker_u1", "CUSTOMS_BROKER")
    keeper = _make_user_headers(session, "keeper_u1", "WAREHOUSE_KEEPER")

    # CUSTOMS_BROKER allowed endpoints
    for url in (
        "/api/v1/cargox/envelopes",
        "/api/v1/customs-clearance",
        "/api/v1/customs-regimes",
        "/api/v1/trade-agreements",
        "/api/v1/regulatory-matrix",
        "/api/v1/demurrage-detention/policies",
    ):
        res = client.get(url, headers=broker)
        assert res.status_code == 200, f"CUSTOMS_BROKER should access {url}, got {res.status_code}: {res.text}"

    # CUSTOMS_BROKER blocked endpoints (release, warehouse, PO creation, finance, audit logs, users)
    assert client.post("/api/v1/customs-clearance/1/complete-release", headers=broker).status_code == 403
    assert client.post("/api/v1/customs-clearance/issue-final-release", headers=broker, json={}).status_code == 403
    assert client.get("/api/v1/warehouse-receiving", headers=broker).status_code == 403
    assert client.get("/api/v1/financial-approval/payment-requests", headers=broker).status_code == 403
    assert client.post("/api/v1/purchase-orders", headers=broker, json={}).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=broker).status_code == 403
    assert client.get("/api/v1/auth/users", headers=broker).status_code == 403

    # WAREHOUSE_KEEPER allowed endpoints
    for url in (
        "/api/v1/warehouse-receiving",
        "/api/v1/inland-transport/bookings",
        "/api/v1/demurrage-detention/policies",
    ):
        res = client.get(url, headers=keeper)
        assert res.status_code == 200, f"WAREHOUSE_KEEPER should access {url}, got {res.status_code}: {res.text}"

    # WAREHOUSE_KEEPER blocked endpoints (customs, CargoX, trade finance, financial approval, PO create, audit logs, users)
    assert client.get("/api/v1/customs-clearance", headers=keeper).status_code == 403
    assert client.get("/api/v1/cargox/envelopes", headers=keeper).status_code == 403
    assert client.get("/api/v1/trade-finance/instruments", headers=keeper).status_code == 403
    assert client.get("/api/v1/financial-approval/payment-requests", headers=keeper).status_code == 403
    assert client.post("/api/v1/purchase-orders", headers=keeper, json={}).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=keeper).status_code == 403
    assert client.get("/api/v1/auth/users", headers=keeper).status_code == 403


def test_legacy_users_retain_all_permissions_after_w28_seed(monkeypatch):
    """Existing users and pre-W2.8 roles lose ZERO permissions after seed_rbac() runs."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    try:
        # Simulate pre-W2.8 seed: only original 6 roles without CUSTOMS_BROKER / WAREHOUSE_KEEPER
        old_roles = [r for r in ROLES_CONFIG if r["code"] not in {"CUSTOMS_BROKER", "WAREHOUSE_KEEPER"}]
        with monkeypatch.context() as m:
            m.setattr("modules.auth.seed_rbac.ROLES_CONFIG", old_roles)
            seed_rbac(db)

        legacy_users = {}
        before_perms = {}
        for role_cfg in old_roles:
            rc = role_cfg["code"]
            role_obj = db.query(Role).filter_by(role_code=rc).one()
            u = User(
                username=f"legacy_{rc.lower()}",
                email=f"legacy_{rc.lower()}@sorour.test",
                full_name=f"Legacy {rc}",
                hashed_password=hash_password("Pass123!"),
                role=rc,
                role_id=role_obj.role_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            legacy_users[rc] = u
        # Give CUSTOMS_OFFICER user an explicit extra grant override
        extra_perm = db.query(Permission).filter_by(permission_code="reports.export").one()
        db.add(UserPermission(user_id=legacy_users["CUSTOMS_OFFICER"].user_id, permission_id=extra_perm.permission_id, is_granted=True))
        db.commit()

        invalidate_permission_cache()
        for rc, u in legacy_users.items():
            before_perms[rc] = get_user_effective_permissions(db, u.user_id)

        # Now run full W2.8 seed_rbac twice
        first_res = seed_rbac(db)
        assert first_res["roles_added"] == 2
        second_res = seed_rbac(db)
        assert second_res["permissions_added"] == 0
        assert second_res["roles_added"] == 0
        assert second_res["role_permissions_linked"] == 0
        assert second_res["users_migrated"] == 0

        invalidate_permission_cache()
        for rc, u in legacy_users.items():
            after_perms = get_user_effective_permissions(db, u.user_id)
            assert before_perms[rc] <= after_perms, (
                f"Legacy user for role {rc} lost permissions: {before_perms[rc] - after_perms}"
            )
        assert "reports.export" in get_user_effective_permissions(db, legacy_users["CUSTOMS_OFFICER"].user_id)
        assert db.query(Role).filter_by(role_code="CUSTOMS_BROKER").first() is not None
        assert db.query(Role).filter_by(role_code="WAREHOUSE_KEEPER").first() is not None
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


def test_one_time_role_grants_only_grant_view_after_pre_w28_historical_batches():
    """Guard against privilege creep in ONE_TIME_ROLE_GRANTS and Wave 1-4 role defaults."""
    from modules.auth.seed_rbac import ONE_TIME_ROLE_GRANTS

    pre_w28_historical_batches = {
        "2026-10-05-phase67-customs-quotation-grants",
        "2026-10-05-gm-purchase-order-grants",
    }
    # Owner-approved non-view grants after W2.8 (RBAC-176, DECISIONS.md 2026-12-14 / 2026-12-19).
    owner_approved_non_view_batches = {
        "2026-12-19-rbac176-master-data-edit-grants": {"master_data.edit"},
    }
    wave14_financial_perms = {"trade_finance.view", "broker_custody.view", "legal_claims.view"}
    # Owner Decision #3: multimodal_freight.manage is granted strictly to air_freight.manage
    # holders (ADMIN, GENERAL_MANAGER, LOGISTICS_OPERATOR, OPERATIONS_MANAGER) with zero widening.
    owner_approved_mm_manage_holders = {"GENERAL_MANAGER", "LOGISTICS_OPERATOR", "OPERATIONS_MANAGER"}
    wave14_non_view_perms = {
        "regulatory_matrix.manage",
        "trade_finance.manage",
        "container_tracking.manage",
        "split_shipments.manage",
        "customs_regimes.manage",
        "customs_regimes.settle",
        "trade_agreements.manage",
        "trade_agreements.verify",
        "broker_custody.manage",
        "legal_claims.settle",
    }

    for batch_id, role_grants in ONE_TIME_ROLE_GRANTS.items():
        if batch_id in pre_w28_historical_batches:
            continue
        allowed_non_view = owner_approved_non_view_batches.get(batch_id, set())
        for role_code, perms in role_grants.items():
            non_view = [p for p in perms if not p.endswith(".view") and p not in allowed_non_view]
            assert not non_view, (
                f"ONE_TIME_ROLE_GRANTS[{batch_id!r}][{role_code!r}] must grant .view only, found: {non_view}"
            )

    wave14_batch = ONE_TIME_ROLE_GRANTS["2026-12-13-wave14-view-grants"]
    for restricted_role in ("LOGISTICS_OPERATOR", "CUSTOMS_OFFICER"):
        granted = set(wave14_batch.get(restricted_role, ()))
        assert not (granted & wave14_financial_perms), (
            f"{restricted_role} must not receive financial views in {wave14_batch}: {granted & wave14_financial_perms}"
        )

    role_map = {r["code"]: set(r["permissions"]) for r in ROLES_CONFIG}
    for existing_role in (
        "GENERAL_MANAGER",
        "LOGISTICS_OPERATOR",
        "CUSTOMS_OFFICER",
        "FINANCE_OFFICER",
        "AUDITOR_VIEWER",
    ):
        assert not (role_map[existing_role] & wave14_non_view_perms), (
            f"ROLES_CONFIG[{existing_role}] must not grant Wave 1-4 write permissions: "
            f"{role_map[existing_role] & wave14_non_view_perms}"
        )
        if existing_role in ("LOGISTICS_OPERATOR", "CUSTOMS_OFFICER"):
            assert not (role_map[existing_role] & wave14_financial_perms), (
                f"ROLES_CONFIG[{existing_role}] must not hold financial views: "
                f"{role_map[existing_role] & wave14_financial_perms}"
            )
        if existing_role not in owner_approved_mm_manage_holders:
            assert "multimodal_freight.manage" not in role_map[existing_role], (
                f"ROLES_CONFIG[{existing_role}] must not hold multimodal_freight.manage (Owner Decision #3)"
            )


def test_screen_permission_map_contract_with_backend_routes():
    """Verify docs/screen_permission_map.json covers every _kScreenAccessRules entry and matches backend routers."""
    import ast
    import json
    import re
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[2]
    map_path = repo_root / "docs" / "screen_permission_map.json"
    assert map_path.exists(), f"Missing contract file: {map_path}"
    contract = json.loads(map_path.read_text(encoding="utf-8"))
    screens = contract["screens"]

    nav_text = (repo_root / "frontend/lib/features/home/widgets/home_sidebar_nav_list.dart").read_text(
        encoding="utf-8"
    )
    rules_block = re.search(
        r"const Map<int, _ScreenAccessRule> _kScreenAccessRules = \{(.*?)\n\};",
        nav_text,
        re.S,
    )
    assert rules_block is not None
    sidebar_indices = {
        m.group(1)
        for m in re.finditer(r"^\s*(\d+):\s*_ScreenAccessRule", rules_block.group(1), re.M)
    }
    assert set(screens.keys()) == sidebar_indices, (
        f"Contract/sidebar key diff: {set(screens.keys()) ^ sidebar_indices}"
    )

    def _resolve_strs(node: ast.AST, str_env: dict[str, str], seq_env: dict[str, list[str]]) -> list[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.Name):
            if node.id in str_env:
                return [str_env[node.id]]
            if node.id in seq_env:
                return list(seq_env[node.id])
        if isinstance(node, ast.Starred):
            return _resolve_strs(node.value, str_env, seq_env)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            res: list[str] = []
            for elt in node.elts:
                res.extend(_resolve_strs(elt, str_env, seq_env))
            return res
        return []

    def _extract_ast_perms(
        node: ast.AST, dep_env: dict[str, list[str]], str_env: dict[str, str], seq_env: dict[str, list[str]]
    ) -> list[str]:
        found: list[str] = []
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                fn_name = (
                    sub.func.id
                    if isinstance(sub.func, ast.Name)
                    else sub.func.attr
                    if isinstance(sub.func, ast.Attribute)
                    else ""
                )
                if fn_name in {"require_permission", "require_any_permission", "require_all_permissions"}:
                    for arg in sub.args:
                        found.extend(_resolve_strs(arg, str_env, seq_env))
                elif fn_name == "Depends" and sub.args and isinstance(sub.args[0], ast.Name):
                    dep_name = sub.args[0].id
                    if dep_name in dep_env:
                        found.extend(dep_env[dep_name])
            elif isinstance(sub, ast.Name) and sub.id in dep_env:
                found.extend(dep_env[sub.id])
        return found

    parsed_cache: dict[str, dict[tuple[str, str], list[str]]] = {}
    for idx, entry in screens.items():
        rfile = entry["router_file"]
        if rfile not in parsed_cache:
            tree = ast.parse((repo_root / rfile).read_text(encoding="utf-8"))
            str_env: dict[str, str] = {}
            seq_env: dict[str, list[str]] = {}
            dep_env: dict[str, list[str]] = {}
            prefix_map: dict[str, tuple[str, list[str]]] = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    name = node.targets[0].id
                    val = node.value
                    if isinstance(val, ast.Call) and isinstance(val.func, ast.Name) and val.func.id == "APIRouter":
                        r_prefix = ""
                        r_deps: list[str] = []
                        for kw in val.keywords:
                            if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                                r_prefix = str(kw.value.value)
                            elif kw.arg == "dependencies":
                                r_deps = _extract_ast_perms(kw.value, dep_env, str_env, seq_env)
                        prefix_map[name] = (r_prefix, r_deps)
                    elif isinstance(val, ast.Constant) and isinstance(val.value, str):
                        str_env[name] = val.value
                    elif isinstance(val, (ast.List, ast.Tuple, ast.Set)):
                        seq_vals = _resolve_strs(val, str_env, seq_env)
                        if seq_vals:
                            seq_env[name] = seq_vals
                    else:
                        p = _extract_ast_perms(val, dep_env, str_env, seq_env)
                        if p:
                            dep_env[name] = p
                elif isinstance(node, ast.FunctionDef):
                    p = _extract_ast_perms(node, dep_env, str_env, seq_env)
                    if p:
                        dep_env[node.name] = p

            route_map: dict[tuple[str, str], list[str]] = {}
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                            method = dec.func.attr.upper()
                            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                                continue
                            r_var = dec.func.value.id if isinstance(dec.func.value, ast.Name) else "router"
                            r_prefix, r_deps = prefix_map.get(r_var, ("", []))
                            subpath = (
                                str(dec.args[0].value)
                                if dec.args and isinstance(dec.args[0], ast.Constant)
                                else ""
                            )
                            perms = sorted(
                                set(
                                    r_deps
                                    + _extract_ast_perms(dec, dep_env, str_env, seq_env)
                                    + _extract_ast_perms(node.args, dep_env, str_env, seq_env)
                                )
                            )
                            route_map[(method, f"{r_prefix}{subpath}")] = perms
            parsed_cache[rfile] = route_map

        key = (entry["endpoint_method"], entry["endpoint_path"])
        assert key in parsed_cache[rfile], f"Screen {idx}: route {key} missing in {rfile}"
        actual_perms = parsed_cache[rfile][key]
        assert actual_perms == sorted(entry["accepted_permissions"]), (
            f"Screen {idx} ({entry['screen_class']}): backend perms {actual_perms} != contract {entry['accepted_permissions']}"
        )
        if entry["auth_only"]:
            assert entry["primary_permission"] is None and not actual_perms
        else:
            assert entry["primary_permission"] in actual_perms


def test_validate_dispatch_enforces_receive_denies_view_only_roles(client, db_session):
    """validate-dispatch mutates DB state (refresh_quarantine_lock -> commit) and requires RECEIVE."""
    session, import_file_id = db_session
    keeper = _make_user_headers(session, "keeper_vd", "WAREHOUSE_KEEPER")
    operator = _make_user_headers(session, "op_vd", "LOGISTICS_OPERATOR")
    gm = _make_user_headers(session, "gm_vd", "GENERAL_MANAGER")
    auditor = _make_user_headers(session, "auditor_vd", "AUDITOR_VIEWER")

    created = client.post("/api/v1/warehouse-receiving", headers=keeper, json=_grn_payload(import_file_id))
    assert created.status_code == 201, created.text
    record_id = created.json()["receiving_id"]

    # View-only roles for warehouse_receiving lose access (403)
    for role_name, hdrs in (("GENERAL_MANAGER", gm), ("AUDITOR_VIEWER", auditor)):
        res = client.post(f"/api/v1/warehouse-receiving/{record_id}/validate-dispatch", headers=hdrs)
        assert res.status_code == 403, f"Expected 403 for {role_name}, got {res.status_code}"

    # Write-capable roles (WAREHOUSE_KEEPER, LOGISTICS_OPERATOR) succeed (200)
    assert (
        client.post(f"/api/v1/warehouse-receiving/{record_id}/validate-dispatch", headers=operator).status_code == 200
    )
    assert (
        client.post(f"/api/v1/warehouse-receiving/{record_id}/validate-dispatch", headers=keeper).status_code == 200
    )



