"""Comprehensive tests for Batch 1 Stage 3 (PR-1C):
DEC-EXT-06/07 Packing Lists, Handling Units, Container Link & Lot Evidence.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.containers.model import ShipmentContainer
from modules.currencies.model import Currency
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.master_items.model import MasterItem
from modules.packing_lists.model import HandlingUnit, PackingList, PackingLotRecord
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]
STAGE2_REV = "f4a7b0c3d5e9"
STAGE3_REV = "a5b8c1d4e6f0"


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    db_file = tmp_path / "packing_lists_stage3.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_rbac(db)
    invalidate_permission_cache()

    def _make_user(username: str, role_code: str) -> User:
        role = db.query(Role).filter(Role.role_code == role_code).one()
        u = User(
            username=username,
            email=f"{username}@sorour.test",
            full_name=username,
            hashed_password=hash_password("Pass123!"),
            role=role.role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        return u

    admin = _make_user("pl_admin", "ADMIN")
    operator = _make_user("pl_operator", "LOGISTICS_OPERATOR")
    broker = _make_user("pl_broker", "CUSTOMS_BROKER")
    viewer = _make_user("pl_viewer", "AUDITOR_VIEWER")

    ccy = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    inc = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    comp = ImportCompany(
        importer_name="Sorour Co",
        entity_type="LOCAL_IMPORTER",
        address="Cairo",
        country="Egypt",
        registration_number="REG-PL1",
        vat_id="VAT-PL1",
        importer_id="IMPID-PL1",
        email="co-pl1@sorour.test",
        phone="01000000000",
        is_active=True,
    )
    sup = Supplier(
        supplier_code="SUP-PL1",
        company_name="Acme Textiles",
        supplier_type="MANUFACTURER",
        registration_type="FACTORY",
        foreign_exporter_id="EXP-PL1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="10 Industrial Ave, Hamburg",
        is_active=True,
    )
    db.add_all([ccy, inc, comp, sup])
    db.flush()

    proj = Project(
        project_code="PRJ-PL1",
        project_name="Packing Test Project",
        project_owner="pl_admin",
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        incoterm_id=inc.incoterm_id,
        budget_currency="USD",
        is_active=True,
    )
    imp = ImportFile(
        import_file_code="IMP-PL-001",
        company_id=comp.company_id,
        company_name=comp.importer_name,
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
    )
    master = MasterItem(
        item_code="SKU-PL-100",
        description_ar="قماش قطن",
        description_en="Cotton Fabric",
        is_active=True,
    )
    db.add_all([proj, imp, master])
    db.flush()

    po = PurchaseOrder(
        po_number="PO-PL-001",
        project_id=proj.project_id,
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        incoterm_id=inc.incoterm_id,
        currency_id=ccy.currency_id,
        is_active=True,
    )
    container = ShipmentContainer(
        container_number="MSCU1234567",
        container_type="40HC",
        import_file_id=imp.import_file_id,
        is_active=True,
    )
    inv = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_role="COMMERCIAL",
        invoice_number="INV-PL-001",
        normalized_invoice_number="INV-PL-001",
        currency_code="USD",
        approval_status="DRAFT",
        created_by="pl_operator",
        updated_by="pl_operator",
    )
    db.add_all([po, container, inv])
    db.flush()

    po_line = POLineItem(
        po_id=po.po_id,
        item_code="SKU-PL-100",
        description_en="Cotton Fabric",
        quantity=Decimal("100.00"),
        unit_of_measure="PCS",
        unit_price=Decimal("10.0000"),
        total_price=Decimal("1000.00"),
    )
    inv_line = SupplierInvoiceLine(
        invoice_id=inv.invoice_id,
        line_no=1,
        line_kind="GOODS",
        master_item_id=master.item_id,
        supplier_item_code_raw="ACME-FAB-1",
        description_en="Cotton Fabric",
        quantity=Decimal("100.0000"),
        uom_code="PCS",
        unit_price_fx=Decimal("10.0000"),
        line_total_fx=Decimal("1000.00"),
    )
    db.add_all([po_line, inv_line])
    db.commit()

    def _headers(user: User) -> dict[str, str]:
        tok = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
        return {"Authorization": f"Bearer {tok}"}

    def _override_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    prev = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = _override_db
    client = TestClient(main.app)
    try:
        yield {
            "client": client,
            "engine": engine,
            "SessionLocal": SessionLocal,
            "db": db,
            "headers": {
                "admin": _headers(admin),
                "operator": _headers(operator),
                "broker": _headers(broker),
                "viewer": _headers(viewer),
            },
            "supplier_id": sup.supplier_id,
            "import_file_id": imp.import_file_id,
            "invoice_id": inv.invoice_id,
            "invoice_line_id": inv_line.invoice_line_id,
            "po_line_item_id": po_line.item_id,
            "master_item_id": master.item_id,
            "container_id": container.container_id,
        }
    finally:
        main.app.dependency_overrides = prev
        db.close()
        engine.dispose()
        invalidate_permission_cache()


def _create_pl(client: TestClient, headers: dict, env: dict, **overrides) -> dict:
    payload = {
        "supplier_id": env["supplier_id"],
        "import_file_id": env["import_file_id"],
        "invoice_id": env["invoice_id"],
        "packing_list_number": "PL-2026-001",
        "packing_date": "2026-12-27",
        "declared_package_count": 2,
        "declared_gross_weight_kg": "500.0000",
        "declared_net_weight_kg": "450.0000",
        "declared_parcel_volume_cbm": "3.5000",
        "declared_loading_volume_cbm": "4.0000",
        "notes": "Initial draft packing list",
        **overrides,
    }
    resp = client.post("/api/v1/packing-lists", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_crud_hierarchy_container_volume_and_version_bumps(env):
    client = env["client"]
    op = env["headers"]["operator"]

    # 1. Create header
    pl = _create_pl(client, op, env)
    pl_id = pl["packing_list_id"]
    assert pl["status"] == "DRAFT"
    assert pl["version"] == 1
    assert pl["computed_package_count"] == 0
    assert Decimal(pl["computed_parcel_volume_cbm"]) == Decimal("0")

    # 2. Update header with optimistic concurrency + stale version 409
    upd = client.put(
        f"/api/v1/packing-lists/{pl_id}",
        json={"notes": "Updated notes", "expected_version": 1},
        headers=op,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["version"] == 2

    stale = client.put(
        f"/api/v1/packing-lists/{pl_id}",
        json={"notes": "Should conflict", "expected_version": 1},
        headers=op,
    )
    assert stale.status_code == 409

    # 3. Add pallet WITHOUT dims or weights (must stay NULL, never fabricated!)
    pallet_resp = client.post(
        f"/api/v1/packing-lists/{pl_id}/units",
        json={
            "unit_code": "PLT-01",
            "unit_type": "PALLET",
            "container_id": env["container_id"],
            "marks_and_numbers": "MARK A",
        },
        headers=op,
    )
    assert pallet_resp.status_code == 201, pallet_resp.text
    pallet = pallet_resp.json()
    assert pallet["volume_cbm"] is None
    assert pallet["gross_weight_kg"] is None
    assert pallet["net_weight_kg"] is None
    assert pallet["container_id"] == env["container_id"]

    # Check packing list version bumped to 3 & computed_package_count == 1
    got = client.get(f"/api/v1/packing-lists/{pl_id}", headers=op).json()
    assert got["version"] == 3
    assert got["computed_package_count"] == 1
    assert Decimal(got["computed_parcel_volume_cbm"]) == Decimal("0")

    # 4. Add carton child with ONLY 2 dims -> volume_cbm must remain NULL
    c1_resp = client.post(
        f"/api/v1/packing-lists/{pl_id}/units",
        json={
            "parent_unit_id": pallet["handling_unit_id"],
            "unit_code": "CTN-01",
            "unit_type": "CARTON",
            "length_cm": "100.000",
            "width_cm": "50.000",
            "gross_weight_kg": "25.5000",
            "net_weight_kg": "22.0000",
        },
        headers=op,
    )
    assert c1_resp.status_code == 201, c1_resp.text
    c1 = c1_resp.json()
    assert c1["volume_cbm"] is None

    # 5. Update carton to add height_cm -> volume_cbm auto-computed strictly from 3 dims
    # 100 * 50 * 40 / 1,000,000 = 0.2000 CBM
    c1_upd = client.put(
        f"/api/v1/packing-lists/units/{c1['handling_unit_id']}",
        json={"height_cm": "40.000"},
        headers=op,
    )
    assert c1_upd.status_code == 200, c1_upd.text
    assert Decimal(c1_upd.json()["volume_cbm"]) == Decimal("0.2000")

    # Verify aggregate pulled from child because parent pallet has NULLs (no double-count)
    got2 = client.get(f"/api/v1/packing-lists/{pl_id}", headers=op).json()
    assert got2["computed_package_count"] == 1  # only top-level pallet
    assert Decimal(got2["computed_parcel_volume_cbm"]) == Decimal("0.2000")
    assert Decimal(got2["computed_gross_weight_kg"]) == Decimal("25.5000")
    assert Decimal(got2["computed_net_weight_kg"]) == Decimal("22.0000")

    # 6. Clear height_cm -> volume_cbm returns to NULL (no stale fabricated volume)
    c1_clear = client.put(
        f"/api/v1/packing-lists/units/{c1['handling_unit_id']}",
        json={"height_cm": None},
        headers=op,
    )
    assert c1_clear.status_code == 200, c1_clear.text
    assert c1_clear.json()["volume_cbm"] is None

    # 7. Explicit volume_cbm preserved even when dims missing
    c2_resp = client.post(
        f"/api/v1/packing-lists/{pl_id}/units",
        json={
            "parent_unit_id": pallet["handling_unit_id"],
            "unit_code": "CTN-02",
            "unit_type": "CARTON",
            "volume_cbm": "0.1500",
            "gross_weight_kg": "10.0000",
            "net_weight_kg": "9.0000",
        },
        headers=op,
    )
    assert c2_resp.status_code == 201, c2_resp.text
    assert Decimal(c2_resp.json()["volume_cbm"]) == Decimal("0.1500")

    # 8. If parent pallet declares its own gross_weight_kg, aggregate does NOT double-count children
    p_wt = client.put(
        f"/api/v1/packing-lists/units/{pallet['handling_unit_id']}",
        json={"gross_weight_kg": "40.0000"},
        headers=op,
    )
    assert p_wt.status_code == 200
    got3 = client.get(f"/api/v1/packing-lists/{pl_id}", headers=op).json()
    assert Decimal(got3["computed_gross_weight_kg"]) == Decimal("40.0000")
    assert Decimal(got3["computed_net_weight_kg"]) == Decimal("31.0000")  # 22 + 9 from children
    assert Decimal(got3["computed_parcel_volume_cbm"]) == Decimal("0.1500")

    # 9. Add / update / delete handling unit content (bumps PL version each time)
    v_before_content = got3["version"]
    cnt = client.post(
        f"/api/v1/packing-lists/units/{c2_resp.json()['handling_unit_id']}/contents",
        json={
            "invoice_line_id": env["invoice_line_id"],
            "po_line_item_id": env["po_line_item_id"],
            "master_item_id": env["master_item_id"],
            "supplier_item_code_raw": "ACME-FAB-1",
            "description_en": "Cotton Fabric Roll",
            "quantity": "50.0000",
            "uom_code": "pcs",
            "color_label": "Navy",
            "net_weight_kg": "9.0000",
        },
        headers=op,
    )
    assert cnt.status_code == 201, cnt.text
    assert cnt.json()["uom_code"] == "PCS"
    assert client.get(f"/api/v1/packing-lists/{pl_id}", headers=op).json()["version"] == v_before_content + 1

    cnt_upd = client.put(
        f"/api/v1/packing-lists/contents/{cnt.json()['content_id']}",
        json={"quantity": "60.0000"},
        headers=op,
    )
    assert cnt_upd.status_code == 200
    assert Decimal(cnt_upd.json()["quantity"]) == Decimal("60.0000")

    cnt_del = client.delete(f"/api/v1/packing-lists/contents/{cnt.json()['content_id']}", headers=op)
    assert cnt_del.status_code == 200

    # 10. Deleting pallet with active child cartons must be rejected (409)
    del_parent = client.delete(f"/api/v1/packing-lists/units/{pallet['handling_unit_id']}", headers=op)
    assert del_parent.status_code == 409
    assert del_parent.json()["detail"]["code"] == "HANDLING_UNIT_HAS_ACTIVE_CHILDREN"

    # 11. Duplicate unit_code on same packing list returns 409
    dup = client.post(
        f"/api/v1/packing-lists/{pl_id}/units",
        json={"unit_code": "PLT-01", "unit_type": "PALLET"},
        headers=op,
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "HANDLING_UNIT_DUPLICATE_CODE"

    # 12. Audit log entries created for CREATE / UPDATE
    db = env["SessionLocal"]()
    try:
        actions = {a.action for a in db.query(AuditLog).filter(AuditLog.entity_type == "PackingList").all()}
        assert {"CREATE", "UPDATE"} <= actions
    finally:
        db.close()


def test_cycle_cross_pl_parent_and_weight_validations(env):
    client = env["client"]
    op = env["headers"]["operator"]

    pl1 = _create_pl(client, op, env, packing_list_number="PL-CYCLE-1")
    pl2 = _create_pl(client, op, env, packing_list_number="PL-CYCLE-2")

    u_a = client.post(
        f"/api/v1/packing-lists/{pl1['packing_list_id']}/units",
        json={"unit_code": "U-A", "unit_type": "PALLET"},
        headers=op,
    ).json()
    u_b = client.post(
        f"/api/v1/packing-lists/{pl1['packing_list_id']}/units",
        json={"unit_code": "U-B", "unit_type": "CARTON", "parent_unit_id": u_a["handling_unit_id"]},
        headers=op,
    ).json()
    u_other = client.post(
        f"/api/v1/packing-lists/{pl2['packing_list_id']}/units",
        json={"unit_code": "U-OTHER", "unit_type": "PALLET"},
        headers=op,
    ).json()

    # Self-parent cycle
    self_cyc = client.put(
        f"/api/v1/packing-lists/units/{u_a['handling_unit_id']}",
        json={"parent_unit_id": u_a["handling_unit_id"]},
        headers=op,
    )
    assert self_cyc.status_code == 422
    assert self_cyc.json()["detail"]["code"] == "HANDLING_UNIT_CYCLE_DETECTED"

    # Ancestor cycle: A -> B -> A
    anc_cyc = client.put(
        f"/api/v1/packing-lists/units/{u_a['handling_unit_id']}",
        json={"parent_unit_id": u_b["handling_unit_id"]},
        headers=op,
    )
    assert anc_cyc.status_code == 422
    assert anc_cyc.json()["detail"]["code"] == "HANDLING_UNIT_CYCLE_DETECTED"

    # 3-node ancestor cycle: A -> B -> C -> A
    u_c = client.post(
        f"/api/v1/packing-lists/{pl1['packing_list_id']}/units",
        json={"unit_code": "U-C", "unit_type": "BAG", "parent_unit_id": u_b["handling_unit_id"]},
        headers=op,
    ).json()
    tri_cyc = client.put(
        f"/api/v1/packing-lists/units/{u_a['handling_unit_id']}",
        json={"parent_unit_id": u_c["handling_unit_id"]},
        headers=op,
    )
    assert tri_cyc.status_code == 422
    assert tri_cyc.json()["detail"]["code"] == "HANDLING_UNIT_CYCLE_DETECTED"

    # Cross-packing-list parent rejected
    cross = client.put(
        f"/api/v1/packing-lists/units/{u_b['handling_unit_id']}",
        json={"parent_unit_id": u_other["handling_unit_id"]},
        headers=op,
    )
    assert cross.status_code == 422
    assert cross.json()["detail"]["code"] == "HANDLING_UNIT_PARENT_INVALID"

    # Net > Gross rejected on packing list create & update
    bad_pl = client.post(
        "/api/v1/packing-lists",
        json={"declared_gross_weight_kg": "10.0", "declared_net_weight_kg": "12.0"},
        headers=op,
    )
    assert bad_pl.status_code == 422

    bad_pl_upd = client.put(
        f"/api/v1/packing-lists/{pl1['packing_list_id']}",
        json={"declared_gross_weight_kg": "10.0", "declared_net_weight_kg": "15.0"},
        headers=op,
    )
    assert bad_pl_upd.status_code == 422
    assert bad_pl_upd.json()["detail"]["code"] == "PACKING_LIST_WEIGHT_INVALID"

    # Net > Gross rejected on handling unit create & update
    bad_unit = client.post(
        f"/api/v1/packing-lists/{pl1['packing_list_id']}/units",
        json={
            "unit_code": "BAD-WT",
            "unit_type": "CARTON",
            "gross_weight_kg": "5.0",
            "net_weight_kg": "6.0",
        },
        headers=op,
    )
    assert bad_unit.status_code == 422

    bad_unit_upd = client.put(
        f"/api/v1/packing-lists/units/{u_b['handling_unit_id']}",
        json={"gross_weight_kg": "5.0", "net_weight_kg": "9.0"},
        headers=op,
    )
    assert bad_unit_upd.status_code == 422
    assert bad_unit_upd.json()["detail"]["code"] == "PACKING_LIST_WEIGHT_INVALID"


def test_lot_evidence_check_api_and_direct_sql_and_lot_separation(env):
    client = env["client"]
    op = env["headers"]["operator"]

    pl1 = _create_pl(client, op, env, packing_list_number="PL-LOT-1")
    pl2 = _create_pl(client, op, env, packing_list_number="PL-LOT-2")
    pl1_id = pl1["packing_list_id"]

    u1 = client.post(
        f"/api/v1/packing-lists/{pl1_id}/units",
        json={"unit_code": "PLT-L1", "unit_type": "PALLET"},
        headers=op,
    ).json()
    u2 = client.post(
        f"/api/v1/packing-lists/{pl2['packing_list_id']}/units",
        json={"unit_code": "PLT-L2", "unit_type": "PALLET"},
        headers=op,
    ).json()

    # Valid UNLINKED lot with separate lot_number and dye_lot_number
    unlinked = client.post(
        f"/api/v1/packing-lists/{pl1_id}/lots",
        json={
            "lot_number": "MFG-LOT-2026-A",
            "dye_lot_number": "DYE-BLUE-09",
            "quantity": "100.0000",
            "uom_code": "m",
            "linkage_evidence_type": "UNLINKED_NO_EVIDENCE",
        },
        headers=op,
    )
    assert unlinked.status_code == 201, unlinked.text
    lot_data = unlinked.json()
    assert lot_data["handling_unit_id"] is None
    assert lot_data["lot_number"] == "MFG-LOT-2026-A"
    assert lot_data["dye_lot_number"] == "DYE-BLUE-09"
    assert lot_data["lot_number"] != lot_data["dye_lot_number"]

    # Valid LINKED lot with explicit evidence
    linked = client.post(
        f"/api/v1/packing-lists/{pl1_id}/lots",
        json={
            "handling_unit_id": u1["handling_unit_id"],
            "lot_number": "MFG-LOT-2026-B",
            "dye_lot_number": "DYE-RED-04",
            "linkage_evidence_type": "PRINTED_ON_LABEL",
            "evidence_reference": "Photo IMG_0012.jpg",
        },
        headers=op,
    )
    assert linked.status_code == 201, linked.text

    # API rejects: linked unit with UNLINKED_NO_EVIDENCE
    bad1 = client.post(
        f"/api/v1/packing-lists/{pl1_id}/lots",
        json={
            "handling_unit_id": u1["handling_unit_id"],
            "lot_number": "LOT-BAD-1",
            "linkage_evidence_type": "UNLINKED_NO_EVIDENCE",
        },
        headers=op,
    )
    assert bad1.status_code == 422

    # API rejects: unlinked unit with PRINTED_ON_LABEL
    bad2 = client.post(
        f"/api/v1/packing-lists/{pl1_id}/lots",
        json={
            "handling_unit_id": None,
            "lot_number": "LOT-BAD-2",
            "linkage_evidence_type": "PRINTED_ON_LABEL",
        },
        headers=op,
    )
    assert bad2.status_code == 422

    # API rejects: PUT transition into invalid combination
    bad_upd = client.put(
        f"/api/v1/packing-lists/lots/{lot_data['lot_record_id']}",
        json={"handling_unit_id": u1["handling_unit_id"]},
        headers=op,
    )
    assert bad_upd.status_code == 422
    assert bad_upd.json()["detail"]["code"] == "PACKING_LOT_EVIDENCE_REQUIRED"

    # API rejects: cross-packing-list unit link
    cross_lot = client.post(
        f"/api/v1/packing-lists/{pl1_id}/lots",
        json={
            "handling_unit_id": u2["handling_unit_id"],
            "lot_number": "LOT-CROSS",
            "linkage_evidence_type": "PACKING_LIST_ROW",
        },
        headers=op,
    )
    assert cross_lot.status_code == 422
    assert cross_lot.json()["detail"]["code"] == "PACKING_LOT_UNIT_INVALID"

    # Direct SQLite CHECK constraint enforcement (bypassing Pydantic/service)
    db = env["SessionLocal"]()
    try:
        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO packing_lot_records "
                    "(packing_list_id, handling_unit_id, lot_number, linkage_evidence_type, created_at, updated_at) "
                    "VALUES (:pl_id, :hu_id, 'SQL-BAD-1', 'UNLINKED_NO_EVIDENCE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"pl_id": pl1_id, "hu_id": u1["handling_unit_id"]},
            )
            db.commit()
        db.rollback()

        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO packing_lot_records "
                    "(packing_list_id, handling_unit_id, lot_number, linkage_evidence_type, created_at, updated_at) "
                    "VALUES (:pl_id, NULL, 'SQL-BAD-2', 'PRINTED_ON_LABEL', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"pl_id": pl1_id},
            )
            db.commit()
        db.rollback()
    finally:
        db.close()

    # Filter unlinked_only works
    unlinked_list = client.get(f"/api/v1/packing-lists/{pl1_id}/lots?unlinked_only=true", headers=op)
    assert unlinked_list.status_code == 200
    assert len(unlinked_list.json()) == 1
    assert unlinked_list.json()[0]["lot_number"] == "MFG-LOT-2026-A"

    # Deleting a handling unit referenced by a packing_lot_records row returns 409
    del_linked_unit = client.delete(f"/api/v1/packing-lists/units/{u1['handling_unit_id']}", headers=op)
    assert del_linked_unit.status_code == 409
    assert del_linked_unit.json()["detail"]["code"] == "HANDLING_UNIT_HAS_ACTIVE_CHILDREN"

    # Unlinking the lot record with UNLINKED_NO_EVIDENCE allows deleting the unit
    unlink_resp = client.put(
        f"/api/v1/packing-lists/lots/{linked.json()['lot_record_id']}",
        json={"handling_unit_id": None, "linkage_evidence_type": "UNLINKED_NO_EVIDENCE"},
        headers=op,
    )
    assert unlink_resp.status_code == 200, unlink_resp.text
    assert unlink_resp.json()["handling_unit_id"] is None

    del_after_unlink = client.delete(f"/api/v1/packing-lists/units/{u1['handling_unit_id']}", headers=op)
    assert del_after_unlink.status_code == 200, del_after_unlink.text
    assert del_after_unlink.json()["deleted"] is True


def test_confirm_lock_soft_delete_and_explicit_null_put_422(env):
    client = env["client"]
    op = env["headers"]["operator"]

    pl = _create_pl(client, op, env, packing_list_number="PL-LOCK-1")
    pl_id = pl["packing_list_id"]
    unit = client.post(
        f"/api/v1/packing-lists/{pl_id}/units",
        json={"unit_code": "PLT-LOCK", "unit_type": "PALLET"},
        headers=op,
    ).json()
    content = client.post(
        f"/api/v1/packing-lists/units/{unit['handling_unit_id']}/contents",
        json={"quantity": "10.0000", "uom_code": "PCS"},
        headers=op,
    ).json()
    lot = client.post(
        f"/api/v1/packing-lists/{pl_id}/lots",
        json={"lot_number": "L-LOCK", "linkage_evidence_type": "UNLINKED_NO_EVIDENCE"},
        headers=op,
    ).json()

    # Explicit JSON null on NOT NULL PUT fields returns 422
    assert client.put(f"/api/v1/packing-lists/units/{unit['handling_unit_id']}", json={"unit_code": None}, headers=op).status_code == 422
    assert client.put(f"/api/v1/packing-lists/units/{unit['handling_unit_id']}", json={"unit_type": None}, headers=op).status_code == 422
    assert client.put(f"/api/v1/packing-lists/contents/{content['content_id']}", json={"quantity": None}, headers=op).status_code == 422
    assert client.put(f"/api/v1/packing-lists/contents/{content['content_id']}", json={"uom_code": None}, headers=op).status_code == 422
    assert client.put(f"/api/v1/packing-lists/lots/{lot['lot_record_id']}", json={"linkage_evidence_type": None}, headers=op).status_code == 422

    # Confirm locks header, unit, content, lot, and soft-delete
    confirmed = client.post(f"/api/v1/packing-lists/{pl_id}/confirm", headers=op)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "CONFIRMED"

    assert client.put(f"/api/v1/packing-lists/{pl_id}", json={"notes": "Nope"}, headers=op).status_code == 409
    assert client.delete(f"/api/v1/packing-lists/{pl_id}", headers=op).status_code == 409
    assert client.post(f"/api/v1/packing-lists/{pl_id}/units", json={"unit_code": "X", "unit_type": "BAG"}, headers=op).status_code == 409
    assert client.put(f"/api/v1/packing-lists/units/{unit['handling_unit_id']}", json={"marks_and_numbers": "Nope"}, headers=op).status_code == 409
    assert client.delete(f"/api/v1/packing-lists/units/{unit['handling_unit_id']}", headers=op).status_code == 409
    assert client.put(f"/api/v1/packing-lists/contents/{content['content_id']}", json={"quantity": "5.0"}, headers=op).status_code == 409
    assert client.delete(f"/api/v1/packing-lists/contents/{content['content_id']}", headers=op).status_code == 409
    assert client.put(f"/api/v1/packing-lists/lots/{lot['lot_record_id']}", json={"notes": "Nope"}, headers=op).status_code == 409
    assert client.delete(f"/api/v1/packing-lists/lots/{lot['lot_record_id']}", headers=op).status_code == 409

    # Confirming again fails with 409
    assert client.post(f"/api/v1/packing-lists/{pl_id}/confirm", headers=op).status_code == 409

    # Draft packing list CAN be soft-deleted
    draft = _create_pl(client, op, env, packing_list_number="PL-DEL-1")
    deleted = client.delete(f"/api/v1/packing-lists/{draft['packing_list_id']}", headers=op)
    assert deleted.status_code == 200
    assert deleted.json()["is_active"] is False

    # Audit log has APPROVE and DELETE
    db = env["SessionLocal"]()
    try:
        actions = {a.action for a in db.query(AuditLog).filter(AuditLog.entity_type == "PackingList").all()}
        assert {"APPROVE", "DELETE"} <= actions
    finally:
        db.close()


def test_rbac_401_and_403(env):
    client = env["client"]
    op = env["headers"]["operator"]
    broker = env["headers"]["broker"]
    viewer = env["headers"]["viewer"]

    # Unauthenticated -> 401
    assert client.get("/api/v1/packing-lists").status_code == 401
    assert client.post("/api/v1/packing-lists", json={}).status_code == 401

    # Viewer can read, cannot write or confirm
    assert client.get("/api/v1/packing-lists", headers=viewer).status_code == 200
    assert client.post("/api/v1/packing-lists", json={}, headers=viewer).status_code == 403

    # Broker has import_documentation.upload (can create draft) but NOT import_documentation.approve
    draft = client.post("/api/v1/packing-lists", json={"packing_list_number": "PL-BRK-1"}, headers=broker)
    assert draft.status_code == 201
    assert client.post(f"/api/v1/packing-lists/{draft.json()['packing_list_id']}/confirm", headers=broker).status_code == 403

    # Operator has approve
    assert client.post(f"/api/v1/packing-lists/{draft.json()['packing_list_id']}/confirm", headers=op).status_code == 200

    # Invalid status query parameter rejected with 422
    assert client.get("/api/v1/packing-lists?status=BOGUS", headers=viewer).status_code == 422


def test_alembic_roundtrip_preserves_existing_rows(tmp_path: Path):
    from database import migration_runner
    from sqlalchemy import inspect

    db_file = tmp_path / "roundtrip_stage3.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as seed_db:
        seed_db.add(
            Supplier(
                supplier_code="LEG-1",
                company_name="Legacy Sup",
                supplier_type="MANUFACTURER",
                registration_type="FACTORY",
                foreign_exporter_id="EXP-LEG1",
                foreign_exporter_country="Germany",
                foreign_exporter_country_code="DE",
                address="Hamburg",
                is_active=True,
            )
        )
        seed_db.commit()

    with engine.begin() as conn:
        for tbl in ("packing_lot_records", "handling_unit_contents", "handling_units", "packing_lists"):
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": STAGE2_REV})

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
    expected_tables = {"packing_lists", "handling_units", "handling_unit_contents", "packing_lot_records"}

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, STAGE3_REV)
        assert expected_tables <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE3_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-1'")).scalar_one() == 1

        # Verify packing_lot_records.handling_unit_id FK uses RESTRICT (consistent with CHECK constraint)
        model_fks = [
            fk for fk in PackingLotRecord.__table__.foreign_keys
            if fk.parent.name == "handling_unit_id"
        ]
        assert len(model_fks) == 1
        assert model_fks[0].ondelete == "RESTRICT"

        reflected_fks = [
            fk for fk in inspect(conn).get_foreign_keys("packing_lot_records")
            if fk.get("constrained_columns") == ["handling_unit_id"]
        ]
        assert len(reflected_fks) == 1
        assert reflected_fks[0].get("options", {}).get("ondelete") == "RESTRICT"

        command.downgrade(cfg, STAGE2_REV)
        assert not (expected_tables & set(inspect(conn).get_table_names()))
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE2_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-1'")).scalar_one() == 1

        command.upgrade(cfg, STAGE3_REV)
        assert expected_tables <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE3_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-1'")).scalar_one() == 1

        # Verify packing_lot_records.handling_unit_id FK uses RESTRICT (consistent with CHECK constraint)
        model_fks = [
            fk for fk in PackingLotRecord.__table__.foreign_keys
            if fk.parent.name == "handling_unit_id"
        ]
        assert len(model_fks) == 1
        assert model_fks[0].ondelete == "RESTRICT"

        reflected_fks = [
            fk for fk in inspect(conn).get_foreign_keys("packing_lot_records")
            if fk.get("constrained_columns") == ["handling_unit_id"]
        ]
        assert len(reflected_fks) == 1
        assert reflected_fks[0].get("options", {}).get("ondelete") == "RESTRICT"
    engine.dispose()
