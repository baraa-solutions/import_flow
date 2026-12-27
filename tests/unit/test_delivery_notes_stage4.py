"""Comprehensive tests for Batch 1 Stage 4 (PR-1D):
DEC-EXT-06/07 Delivery Notes, Lines & Controlled Read-Only Cutover Projection Helper.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
import settings
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency
from modules.delivery_notes.model import DeliveryNote, DeliveryNoteLine
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.packing_lists.model import HandlingUnit, PackingList
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
)
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

STAGE3_REV = "a5b8c1d4e6f0"
STAGE4_REV = "b6c9d2e5f7a1"


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    db_file = tmp_path / "delivery_notes_stage4.db"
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

    admin = _make_user("dn_admin", "ADMIN")
    operator = _make_user("dn_operator", "LOGISTICS_OPERATOR")
    broker = _make_user("dn_broker", "CUSTOMS_BROKER")
    viewer = _make_user("dn_viewer", "AUDITOR_VIEWER")

    ccy = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    inc = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    comp = ImportCompany(
        importer_name="Sorour Co",
        entity_type="LOCAL_IMPORTER",
        address="Cairo",
        country="Egypt",
        registration_number="REG-DN1",
        vat_id="VAT-DN1",
        importer_id="IMPID-DN1",
        email="co-dn1@sorour.test",
        phone="01000000000",
        is_active=True,
    )
    sup = Supplier(
        supplier_code="SUP-DN1",
        company_name="Acme Textiles",
        supplier_type="MANUFACTURER",
        registration_type="FACTORY",
        foreign_exporter_id="EXP-DN1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="10 Industrial Ave, Hamburg",
        is_active=True,
    )
    db.add_all([ccy, inc, comp, sup])
    db.flush()

    proj = Project(
        project_code="PRJ-DN1",
        project_name="Delivery Note Test Project",
        project_owner="dn_admin",
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        incoterm_id=inc.incoterm_id,
        budget_currency="USD",
        is_active=True,
    )
    imp = ImportFile(
        import_file_code="IMP-DN-001",
        company_id=comp.company_id,
        company_name=comp.importer_name,
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
        invoices_data=[
            {"invoice_no": "LEGACY-PI-1", "date": "2026-12-01", "amount": 5000.0, "currency": "USD"},
            {"invoice_no": "LEGACY-CI-1", "date": "2026-12-05", "amount": 12000.0, "currency": "USD"},
        ],
        packing_lists_data=[
            {"pl_no": "LEGACY-PL-1", "date": "2026-12-05", "total_packages": 2},
        ],
    )
    db.add_all([proj, imp])
    db.flush()

    po = PurchaseOrder(
        po_number="PO-DN-001",
        company_id=comp.company_id,
        supplier_id=sup.supplier_id,
        project_id=proj.project_id,
        currency_id=ccy.currency_id,
        incoterm_id=inc.incoterm_id,
        is_active=True,
    )
    db.add(po)
    db.flush()

    po_line = POLineItem(
        po_id=po.po_id,
        item_code="SKU-DN-100",
        description_en="Cotton Fabric",
        quantity=Decimal("100.00"),
        unit_of_measure="MTR",
        unit_price=Decimal("12.0000"),
        total_price=Decimal("1200.00"),
    )
    db.add(po_line)
    db.flush()

    doc = ImportSupplierDocument(
        document_uid="UID-DN-001",
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        doc_category="DELIVERY_NOTE",
        external_doc_number="DN-SRC-001",
        lifecycle_status="DRAFT",
    )
    db.add(doc)
    db.flush()

    doc_ver = ImportSupplierDocumentVersion(
        document_id=doc.document_id,
        version_no=1,
        file_storage_path="/tmp/dn_src_001.pdf",
        file_sha256="a" * 64,
        source_channel="MANUAL_UPLOAD",
        review_status="APPROVED",
    )
    db.add(doc_ver)
    db.flush()

    inv_final = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_role="FINAL",
        invoice_number="CI-DN-001",
        normalized_invoice_number="CI-DN-001",
        currency_code="USD",
        computed_total_fx=Decimal("12000.00"),
        subtotal_goods_fx=Decimal("12000.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    inv_proforma = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_role="PROFORMA",
        invoice_number="PI-DN-001",
        normalized_invoice_number="PI-DN-001",
        currency_code="USD",
        computed_total_fx=Decimal("99999.00"),
        subtotal_goods_fx=Decimal("99999.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    inv_credit = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_role="CREDIT_NOTE",
        invoice_number="CN-DN-001",
        normalized_invoice_number="CN-DN-001",
        currency_code="USD",
        computed_total_fx=Decimal("1500.00"),
        subtotal_goods_fx=Decimal("1500.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    inv_draft = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_role="COMMERCIAL",
        invoice_number="CI-DN-DRAFT",
        normalized_invoice_number="CI-DN-DRAFT",
        currency_code="USD",
        computed_total_fx=Decimal("7777.00"),
        subtotal_goods_fx=Decimal("7777.00"),
        approval_status="DRAFT",
        is_active=True,
    )
    db.add_all([inv_final, inv_proforma, inv_credit, inv_draft])
    db.flush()

    inv_line = SupplierInvoiceLine(
        invoice_id=inv_final.invoice_id,
        line_no=1,
        line_kind="GOODS",
        quantity=Decimal("100.0000"),
        uom_code="MTR",
        unit_price_fx=Decimal("120.0000"),
        line_total_fx=Decimal("12000.00"),
    )
    db.add(inv_line)
    db.flush()

    pl = PackingList(
        supplier_id=sup.supplier_id,
        import_file_id=imp.import_file_id,
        invoice_id=inv_final.invoice_id,
        packing_list_number="PL-DN-001",
        status="DRAFT",
        is_active=True,
    )
    db.add(pl)
    db.flush()

    hu_active = HandlingUnit(
        packing_list_id=pl.packing_list_id,
        unit_code="PLT-ACTIVE-1",
        unit_type="PALLET",
        is_active=True,
    )
    hu_inactive = HandlingUnit(
        packing_list_id=pl.packing_list_id,
        unit_code="PLT-INACTIVE-1",
        unit_type="PALLET",
        is_active=False,
    )
    db.add_all([hu_active, hu_inactive])
    db.commit()

    def _hdr(u: User) -> dict:
        token = create_access_token({"sub": str(u.user_id), "role": u.role, "tv": u.token_version or 0})
        return {"Authorization": f"Bearer {token}"}

    def _override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    prev_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(main.app)

    ctx = {
        "client": client,
        "SessionLocal": SessionLocal,
        "engine": engine,
        "headers": {
            "admin": _hdr(admin),
            "operator": _hdr(operator),
            "broker": _hdr(broker),
            "viewer": _hdr(viewer),
        },
        "ids": {
            "supplier_id": sup.supplier_id,
            "import_file_id": imp.import_file_id,
            "document_id": doc.document_id,
            "source_version_id": doc_ver.version_id,
            "po_line_item_id": po_line.item_id,
            "invoice_line_id": inv_line.invoice_line_id,
            "packing_list_id": pl.packing_list_id,
            "hu_active_id": hu_active.handling_unit_id,
            "hu_inactive_id": hu_inactive.handling_unit_id,
        },
    }
    try:
        yield ctx
    finally:
        main.app.dependency_overrides = prev_overrides
        db.close()
        engine.dispose()
        invalidate_permission_cache()


def test_crud_version_bumps_and_lot_dye_lot_separation(env):
    client = env["client"]
    op = env["headers"]["operator"]
    ids = env["ids"]

    create_resp = client.post(
        "/api/v1/delivery-notes",
        json={
            "document_id": ids["document_id"],
            "source_version_id": ids["source_version_id"],
            "supplier_id": ids["supplier_id"],
            "import_file_id": ids["import_file_id"],
            "dn_number": "DN-2026-001",
            "dn_date": "2026-12-27",
            "received_at_location": "Alexandria Warehouse A",
            "notes": "Initial draft",
            "lines": [
                {
                    "line_no": 1,
                    "invoice_line_id": ids["invoice_line_id"],
                    "po_line_item_id": ids["po_line_item_id"],
                    "handling_unit_id": ids["hu_active_id"],
                    "delivered_qty": "40.5000",
                    "uom_code": "mtr",
                    "lot_number": "PROD-LOT-99",
                    "dye_lot_number": "DYE-BLUE-04",
                    "notes": "First pallet",
                }
            ],
        },
        headers=op,
    )
    assert create_resp.status_code == 201, create_resp.text
    dn = create_resp.json()
    dn_id = dn["delivery_note_id"]
    assert dn["status"] == "DRAFT"
    assert dn["version"] == 1
    assert dn["is_active"] is True
    assert len(dn["lines"]) == 1
    line1 = dn["lines"][0]
    assert line1["uom_code"] == "MTR"
    assert line1["lot_number"] == "PROD-LOT-99"
    assert line1["dye_lot_number"] == "DYE-BLUE-04"
    assert line1["lot_number"] != line1["dye_lot_number"]

    # Header update bumps version (1 -> 2)
    upd = client.put(
        f"/api/v1/delivery-notes/{dn_id}",
        json={"received_at_location": "Cairo Hub B", "expected_version": 1},
        headers=op,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["version"] == 2
    assert upd.json()["received_at_location"] == "Cairo Hub B"

    # Stale expected_version -> 409
    stale_hdr = client.put(
        f"/api/v1/delivery-notes/{dn_id}",
        json={"notes": "stale write", "expected_version": 1},
        headers=op,
    )
    assert stale_hdr.status_code == 409

    # Add line bumps header version (2 -> 3)
    add_l2 = client.post(
        f"/api/v1/delivery-notes/{dn_id}/lines",
        json={
            "line_no": 2,
            "delivered_qty": "25.0000",
            "uom_code": "MTR",
            "lot_number": "PROD-LOT-100",
            "dye_lot_number": None,
            "expected_version": 2,
        },
        headers=op,
    )
    assert add_l2.status_code == 201, add_l2.text
    line2 = add_l2.json()
    assert line2["lot_number"] == "PROD-LOT-100"
    assert line2["dye_lot_number"] is None
    assert client.get(f"/api/v1/delivery-notes/{dn_id}", headers=op).json()["version"] == 3

    # Duplicate line_no on create / add / update -> 409
    dup_add = client.post(
        f"/api/v1/delivery-notes/{dn_id}/lines",
        json={"line_no": 1, "delivered_qty": "5.0000", "uom_code": "MTR"},
        headers=op,
    )
    assert dup_add.status_code == 409
    assert dup_add.json()["detail"]["code"] == "DELIVERY_NOTE_DUPLICATE_LINE_NO"

    dup_upd = client.put(
        f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}",
        json={"line_no": 1},
        headers=op,
    )
    assert dup_upd.status_code == 409

    # Explicit JSON null on NOT NULL PUT line fields -> 422
    for null_field in ("line_no", "delivered_qty", "uom_code"):
        bad = client.put(
            f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}",
            json={null_field: None},
            headers=op,
        )
        assert bad.status_code == 422, f"{null_field}=null should be 422"

    # Inactive or nonexistent handling_unit_id -> 422
    bad_hu_inactive = client.post(
        f"/api/v1/delivery-notes/{dn_id}/lines",
        json={
            "line_no": 3,
            "handling_unit_id": ids["hu_inactive_id"],
            "delivered_qty": "1.0000",
            "uom_code": "MTR",
        },
        headers=op,
    )
    assert bad_hu_inactive.status_code == 422
    assert bad_hu_inactive.json()["detail"]["code"] == "DELIVERY_NOTE_HANDLING_UNIT_INVALID"

    bad_hu_missing = client.put(
        f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}",
        json={"handling_unit_id": 999999},
        headers=op,
    )
    assert bad_hu_missing.status_code == 422

    # Update line bumps header version (3 -> 4) and keeps lot/dye_lot separate
    upd_l2 = client.put(
        f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}",
        json={"dye_lot_number": "DYE-GREEN-07", "expected_version": 3},
        headers=op,
    )
    assert upd_l2.status_code == 200, upd_l2.text
    assert upd_l2.json()["lot_number"] == "PROD-LOT-100"
    assert upd_l2.json()["dye_lot_number"] == "DYE-GREEN-07"
    assert client.get(f"/api/v1/delivery-notes/{dn_id}", headers=op).json()["version"] == 4

    # Stale expected_version on line delete -> 409
    assert (
        client.delete(
            f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}?expected_version=2",
            headers=op,
        ).status_code
        == 409
    )

    # Delete line bumps header version (4 -> 5)
    del_l2 = client.delete(
        f"/api/v1/delivery-notes/lines/{line2['dn_line_id']}?expected_version=4",
        headers=op,
    )
    assert del_l2.status_code == 200
    assert client.get(f"/api/v1/delivery-notes/{dn_id}", headers=op).json()["version"] == 5

    # Duplicate line_no inside initial create payload -> 409
    dup_create = client.post(
        "/api/v1/delivery-notes",
        json={
            "dn_number": "DN-DUP-INIT",
            "lines": [
                {"line_no": 1, "delivered_qty": "1.0", "uom_code": "PCS"},
                {"line_no": 1, "delivered_qty": "2.0", "uom_code": "PCS"},
            ],
        },
        headers=op,
    )
    assert dup_create.status_code == 409


def test_confirm_lock_soft_delete_and_audit_log(env):
    client = env["client"]
    op = env["headers"]["operator"]

    dn = client.post(
        "/api/v1/delivery-notes",
        json={
            "dn_number": "DN-LOCK-1",
            "lines": [{"line_no": 1, "delivered_qty": "10.0000", "uom_code": "PCS"}],
        },
        headers=op,
    ).json()
    dn_id = dn["delivery_note_id"]
    line_id = dn["lines"][0]["dn_line_id"]

    # Confirm with stale version -> 409
    assert (
        client.post(f"/api/v1/delivery-notes/{dn_id}/confirm?expected_version=99", headers=op).status_code
        == 409
    )

    # Confirm succeeds and bumps version (1 -> 2)
    conf = client.post(f"/api/v1/delivery-notes/{dn_id}/confirm?expected_version=1", headers=op)
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "CONFIRMED"
    assert conf.json()["version"] == 2

    # Confirmed DN rejects all header/line edits, deletes, and re-confirm -> 409
    assert client.put(f"/api/v1/delivery-notes/{dn_id}", json={"notes": "nope"}, headers=op).status_code == 409
    assert client.delete(f"/api/v1/delivery-notes/{dn_id}", headers=op).status_code == 409
    assert client.post(f"/api/v1/delivery-notes/{dn_id}/confirm", headers=op).status_code == 409
    assert (
        client.post(
            f"/api/v1/delivery-notes/{dn_id}/lines",
            json={"line_no": 2, "delivered_qty": "1.0", "uom_code": "PCS"},
            headers=op,
        ).status_code
        == 409
    )
    assert (
        client.put(f"/api/v1/delivery-notes/lines/{line_id}", json={"notes": "nope"}, headers=op).status_code
        == 409
    )
    assert client.delete(f"/api/v1/delivery-notes/lines/{line_id}", headers=op).status_code == 409

    # Draft DN can be soft-deleted (bumps version 1 -> 2) and then rejects mutations -> 404
    draft = client.post(
        "/api/v1/delivery-notes",
        json={
            "dn_number": "DN-DEL-1",
            "lines": [{"line_no": 1, "delivered_qty": "5.0000", "uom_code": "PCS"}],
        },
        headers=op,
    ).json()
    draft_id = draft["delivery_note_id"]
    draft_line_id = draft["lines"][0]["dn_line_id"]
    assert client.delete(f"/api/v1/delivery-notes/{draft_id}?expected_version=99", headers=op).status_code == 409
    deleted = client.delete(f"/api/v1/delivery-notes/{draft_id}?expected_version=1", headers=op)
    assert deleted.status_code == 200
    assert deleted.json()["is_active"] is False
    assert deleted.json()["version"] == 2

    # Soft-deleted DN rejects subsequent edits/confirms/deletes/line mutations with 404
    assert client.put(f"/api/v1/delivery-notes/{draft_id}", json={"notes": "after del"}, headers=op).status_code == 404
    assert client.post(f"/api/v1/delivery-notes/{draft_id}/confirm", headers=op).status_code == 404
    assert client.delete(f"/api/v1/delivery-notes/{draft_id}", headers=op).status_code == 404
    assert (
        client.put(f"/api/v1/delivery-notes/lines/{draft_line_id}", json={"notes": "after del"}, headers=op).status_code
        == 404
    )

    # Audit log records CREATE, UPDATE, APPROVE, DELETE
    with env["SessionLocal"]() as db:
        actions = {a.action for a in db.query(AuditLog).filter(AuditLog.entity_type == "DeliveryNote").all()}
        assert {"CREATE", "APPROVE", "DELETE"} <= actions


def test_delete_handling_unit_blocked_while_referenced_by_dn_line(env):
    client = env["client"]
    op = env["headers"]["operator"]
    viewer = env["headers"]["viewer"]
    ids = env["ids"]
    hu_id = ids["hu_active_id"]
    pl_id = ids["packing_list_id"]

    # Create a draft delivery note referencing the active handling unit
    create_resp = client.post(
        "/api/v1/delivery-notes",
        json={
            "dn_number": "DN-HU-GUARD-1",
            "lines": [
                {
                    "line_no": 1,
                    "handling_unit_id": hu_id,
                    "delivered_qty": "10.0000",
                    "uom_code": "PCS",
                }
            ],
        },
        headers=op,
    )
    assert create_resp.status_code == 201, create_resp.text
    dn = create_resp.json()
    line_id = dn["lines"][0]["dn_line_id"]

    # Deleting the handling unit while referenced by a DN line -> 409
    blocked = client.delete(f"/api/v1/packing-lists/units/{hu_id}", headers=op)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["detail"]["code"] == "HANDLING_UNIT_HAS_ACTIVE_CHILDREN"

    # Unit must remain active in its packing list
    pl_units = client.get(f"/api/v1/packing-lists/{pl_id}", headers=viewer).json()["handling_units"]
    assert any(u["handling_unit_id"] == hu_id and u["is_active"] is True for u in pl_units)

    # Unlinking the line removes the reference; re-linking blocks deletion again
    unlink_resp = client.put(
        f"/api/v1/delivery-notes/lines/{line_id}",
        json={"handling_unit_id": None},
        headers=op,
    )
    assert unlink_resp.status_code == 200, unlink_resp.text
    assert unlink_resp.json()["handling_unit_id"] is None

    relink_resp = client.put(
        f"/api/v1/delivery-notes/lines/{line_id}",
        json={"handling_unit_id": hu_id},
        headers=op,
    )
    assert relink_resp.status_code == 200, relink_resp.text
    blocked_again = client.delete(f"/api/v1/packing-lists/units/{hu_id}", headers=op)
    assert blocked_again.status_code == 409, blocked_again.text
    assert blocked_again.json()["detail"]["code"] == "HANDLING_UNIT_HAS_ACTIVE_CHILDREN"

    # Deleting the DN line allows deleting the handling unit -> 200
    del_line = client.delete(f"/api/v1/delivery-notes/lines/{line_id}", headers=op)
    assert del_line.status_code == 200, del_line.text

    del_unit = client.delete(f"/api/v1/packing-lists/units/{hu_id}", headers=op)
    assert del_unit.status_code == 200, del_unit.text
    assert del_unit.json() == {"deleted": True, "handling_unit_id": hu_id}


def test_cutover_projection_read_only_and_excludes_proforma(env):
    client = env["client"]
    op = env["headers"]["operator"]
    viewer = env["headers"]["viewer"]
    imp_id = env["ids"]["import_file_id"]
    sup_id = env["ids"]["supplier_id"]

    # Add EUR COMMERCIAL + EUR DEBIT_NOTE invoices to verify DEBIT_NOTE sign and multi-currency isolation
    with env["SessionLocal"]() as db:
        db.add_all(
            [
                SupplierInvoice(
                    supplier_id=sup_id,
                    import_file_id=imp_id,
                    invoice_role="COMMERCIAL",
                    invoice_number="CI-DN-EUR-001",
                    normalized_invoice_number="CI-DN-EUR-001",
                    currency_code="EUR",
                    computed_total_fx=Decimal("4000.00"),
                    subtotal_goods_fx=Decimal("4000.00"),
                    approval_status="APPROVED",
                    is_active=True,
                ),
                SupplierInvoice(
                    supplier_id=sup_id,
                    import_file_id=imp_id,
                    invoice_role="DEBIT_NOTE",
                    invoice_number="DN-FIN-EUR-001",
                    normalized_invoice_number="DN-FIN-EUR-001",
                    currency_code="EUR",
                    computed_total_fx=Decimal("325.50"),
                    subtotal_goods_fx=Decimal("325.50"),
                    approval_status="APPROVED",
                    is_active=True,
                ),
            ]
        )
        db.commit()

    # Create 1 draft and 1 confirmed delivery note on the file
    dn1 = client.post(
        "/api/v1/delivery-notes",
        json={"import_file_id": imp_id, "dn_number": "DN-PROJ-1"},
        headers=op,
    ).json()
    client.post(f"/api/v1/delivery-notes/{dn1['delivery_note_id']}/confirm", headers=op)
    client.post(
        "/api/v1/delivery-notes",
        json={"import_file_id": imp_id, "dn_number": "DN-PROJ-2"},
        headers=op,
    )

    # Capture legacy JSON before calling endpoint
    with env["SessionLocal"]() as db:
        before_file = db.query(ImportFile).filter(ImportFile.import_file_id == imp_id).one()
        before_inv_json = before_file.invoices_data
        before_pl_json = before_file.packing_lists_data

    resp = client.get(f"/api/v1/delivery-notes/cutover-projection/{imp_id}", headers=viewer)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["read_only"] is True
    assert data["projection_mode"] == "READ_ONLY_LEGACY_COMPAT"
    assert data["use_relational_supplier_invoices"] is False
    assert settings.USE_RELATIONAL_SUPPLIER_INVOICES is False
    assert data["legacy_invoices_data_count"] == 2
    assert data["legacy_packing_lists_data_count"] == 1
    assert data["relational_total_invoices_count"] == 6
    assert data["relational_proforma_invoices_count"] == 1
    # Only APPROVED eligible roles count:
    # - USD: FINAL (12000.00) + CREDIT_NOTE (-1500.00) = 10500.00
    # - EUR: COMMERCIAL (4000.00) + DEBIT_NOTE (+325.50) = 4325.50
    # PROFORMA (99999.00) and DRAFT (7777.00) excluded; currency keys never mix.
    assert data["relational_approved_final_invoices_count"] == 4
    balances = data["relational_approved_final_balance_by_currency"]
    assert set(balances.keys()) == {"USD", "EUR"}
    assert balances == {"EUR": "4325.50", "USD": "10500.00"}
    assert data["relational_packing_lists_count"] == 1
    assert data["relational_delivery_notes_count"] == 2
    assert data["relational_confirmed_delivery_notes_count"] == 1
    assert data["has_legacy_relational_invoice_gap"] is True

    # Verify import_files.invoices_data and packing_lists_data were NOT mutated
    with env["SessionLocal"]() as db:
        after_file = db.query(ImportFile).filter(ImportFile.import_file_id == imp_id).one()
        assert after_file.invoices_data == before_inv_json
        assert after_file.packing_lists_data == before_pl_json

    # Missing import_file_id -> 404
    assert client.get("/api/v1/delivery-notes/cutover-projection/999999", headers=viewer).status_code == 404


def test_rbac_401_403_and_invalid_status_query(env):
    client = env["client"]
    op = env["headers"]["operator"]
    broker = env["headers"]["broker"]
    viewer = env["headers"]["viewer"]
    imp_id = env["ids"]["import_file_id"]

    # Unauthenticated -> 401
    assert client.get("/api/v1/delivery-notes").status_code == 401
    assert client.get(f"/api/v1/delivery-notes/cutover-projection/{imp_id}").status_code == 401
    assert client.post("/api/v1/delivery-notes", json={}).status_code == 401

    # Viewer can read list & projection, cannot create/confirm
    assert client.get("/api/v1/delivery-notes", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/delivery-notes/cutover-projection/{imp_id}", headers=viewer).status_code == 200
    assert client.post("/api/v1/delivery-notes", json={}, headers=viewer).status_code == 403

    # Broker has upload (can create draft) but NOT approve
    draft = client.post("/api/v1/delivery-notes", json={"dn_number": "DN-BRK-1"}, headers=broker)
    assert draft.status_code == 201
    assert client.post(f"/api/v1/delivery-notes/{draft.json()['delivery_note_id']}/confirm", headers=broker).status_code == 403

    # Operator has approve
    assert client.post(f"/api/v1/delivery-notes/{draft.json()['delivery_note_id']}/confirm", headers=op).status_code == 200

    # Bogus status query param -> 422
    assert client.get("/api/v1/delivery-notes?status=BOGUS", headers=viewer).status_code == 422


def test_alembic_roundtrip_and_restrict_fk(tmp_path: Path):
    from database import migration_runner

    db_file = tmp_path / "roundtrip_stage4.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as seed_db:
        seed_db.add(
            Supplier(
                supplier_code="LEG-DN-1",
                company_name="Legacy Sup DN",
                supplier_type="MANUFACTURER",
                registration_type="FACTORY",
                foreign_exporter_id="EXP-LEGDN1",
                foreign_exporter_country="Germany",
                foreign_exporter_country_code="DE",
                address="Hamburg",
                is_active=True,
            )
        )
        seed_db.commit()

    with engine.begin() as conn:
        for tbl in ("delivery_note_lines", "delivery_notes"):
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": STAGE3_REV})

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
    expected_tables = {"delivery_notes", "delivery_note_lines"}

    def _assert_restrict_fk(conn) -> None:
        model_fks = [
            fk for fk in DeliveryNoteLine.__table__.foreign_keys if fk.parent.name == "handling_unit_id"
        ]
        assert len(model_fks) == 1
        assert model_fks[0].ondelete == "RESTRICT"

        reflected_fks = [
            fk
            for fk in inspect(conn).get_foreign_keys("delivery_note_lines")
            if fk.get("constrained_columns") == ["handling_unit_id"]
        ]
        assert len(reflected_fks) == 1
        assert reflected_fks[0].get("options", {}).get("ondelete") == "RESTRICT"

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, STAGE4_REV)
        assert expected_tables <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE4_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-DN-1'")).scalar_one() == 1
        _assert_restrict_fk(conn)

        command.downgrade(cfg, STAGE3_REV)
        assert not (expected_tables & set(inspect(conn).get_table_names()))
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE3_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-DN-1'")).scalar_one() == 1

        command.upgrade(cfg, STAGE4_REV)
        assert expected_tables <= set(inspect(conn).get_table_names())
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE4_REV
        assert conn.execute(text("SELECT COUNT(*) FROM suppliers WHERE supplier_code='LEG-DN-1'")).scalar_one() == 1
        _assert_restrict_fk(conn)
    engine.dispose()
