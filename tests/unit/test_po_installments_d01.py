"""Comprehensive unit & integration tests for Batch 2 Stage 1 (PR-2A / D01):
PO Payment Installments, Event-Linked Due Dates, Overdue Alerts, and File Closure Gate Block.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database import migration_runner
from database.database import Base, get_db
from modules.air_freight.model import AirShipmentRecord
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_tariff.model import CustomsTariff
from modules.file_closure.service import (
    confirm_dossier_export_service,
    get_closure_precheck_service,
    official_close_import_file_service,
)
from modules.file_closure.schemas import DossierExportConfirmRequest, FileClosureCreate
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.freight_booking.model import ShipmentBooking, ShipmentEtaTrackingLog
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import DraftBLReviewSession
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.notifications.expiry_checker import ExpiryCheckerService
from modules.notifications.model import SystemNotification
from modules.projects.model import Project
from modules.purchase_orders.installment_service import compute_due_date, resolve_trigger_date
from modules.purchase_orders.model import POPaymentInstallment, POShipmentAllocation, PurchaseOrder
from modules.purchase_orders.schemas import POLineItemCreate, PurchaseOrderCreate, PurchaseOrderUpdate
from modules.purchase_orders.service import PurchaseOrderService
from modules.record_locks.service import EDIT_LOCK_HEADER
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from utils.cache_manager import memory_cache


@pytest.fixture()
def env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)

    roles_by_code = {r.role_code: r for r in db.query(Role).all()}
    users_spec = [
        ("admin_d01", "ADMIN"),
        ("finance_d01", "FINANCE_OFFICER"),
        ("logistics_d01", "LOGISTICS_OPERATOR"),
        ("viewer_d01", "AUDITOR_VIEWER"),
    ]
    tokens: Dict[str, str] = {}
    for uname, rcode in users_spec:
        u = User(
            username=uname,
            email=f"{uname}@test.local",
            hashed_password=hash_password("TestPass123!"),
            full_name=uname,
            role=rcode,
            role_id=roles_by_code[rcode].role_id,
            is_active=True,
            must_change_password=False,
        )
        db.add(u)
        db.flush()
        tokens[uname] = create_access_token({"sub": str(u.user_id), "tv": u.token_version or 0})

    company = ImportCompany(
        importer_name="D01 Importer Co",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-D01",
        vat_id="VAT-D01",
        registration_number="REG-D01",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code="SUP-D01",
        company_name="D01 Supplier Co",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-D01",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    tariff = CustomsTariff(
        hs_code="85414000",
        hs_description="Solar Panels",
        customs_duty_rate=5.0,
        vat_rate=14.0,
        is_active=True,
    )
    db.add_all([company, supplier, incoterm, usd, eur, tariff])
    db.flush()

    db.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            customs_rate=50.0,
            commercial_rate=50.0,
            effective_date=date.today(),
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            customs_rate=54.0,
            commercial_rate=54.0,
            effective_date=date.today(),
            is_active=True,
        ),
    ])

    project = Project(
        project_code="PRJ-D01-01",
        project_name="D01 Project",
        project_owner="Owner",
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=incoterm.incoterm_id,
        is_active=True,
    )
    db.add(project)
    db.commit()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    prev = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)

    try:
        yield {
            "client": client,
            "db": db,
            "SessionLocal": TestingSessionLocal,
            "tokens": tokens,
            "company": company,
            "supplier": supplier,
            "incoterm": incoterm,
            "usd": usd,
            "eur": eur,
            "project": project,
            "tariff": tariff,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev)
        memory_cache.clear_all()
        db.close()
        engine.dispose()


def _hdr(token: str, lock_token: str | None = None) -> Dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if lock_token:
        headers[EDIT_LOCK_HEADER] = lock_token
    return headers


def _create_po(
    db,
    env_dict,
    *,
    po_number: str = "PO-D01-001",
    qty: float = 10.0,
    unit_price: float = 100.0,
    import_file_id: int | None = None,
    currency_id: int | None = None,
):
    svc = PurchaseOrderService(db)
    data = PurchaseOrderCreate(
        po_number=po_number,
        import_file_id=import_file_id,
        project_id=env_dict["project"].project_id,
        company_id=env_dict["company"].company_id,
        supplier_id=env_dict["supplier"].supplier_id,
        incoterm_id=env_dict["incoterm"].incoterm_id,
        currency_id=currency_id or env_dict["usd"].currency_id,
        exchange_rate=50.0,
        items=[
            POLineItemCreate(
                item_code="SOLAR-1",
                description_en="Solar Module",
                tariff_id=env_dict["tariff"].tariff_id,
                quantity=qty,
                unit_price=unit_price,
            )
        ],
    )
    return svc.create(data, current_user_name="admin_d01", actor_is_admin=True)


def _create_closure_ready_file(db, env_dict, *, code: str = "IMP-D01-CLS-01") -> ImportFile:
    now_utc = datetime.now(timezone.utc)
    imp = ImportFile(
        import_file_code=code,
        company_id=env_dict["company"].company_id,
        company_name=env_dict["company"].importer_name,
        supplier_id=env_dict["supplier"].supplier_id,
        supplier_name=env_dict["supplier"].company_name,
        status="Under Settlement",
        shipment_mode="Sea FCL",
        incoterm_code="FOB",
        acid_number="1234567890123456789",
        form46_no="DEC-46-D01",
        customs_release_permit_no="REL-D01-01",
        customs_released_at=now_utc,
        is_customs_released=True,
        empty_containers_returned_at=now_utc,
        empty_containers_eir_numbers="EIR-D01",
        financial_settlement_status="SETTLED",
        actual_landed_cost_total_egp=125000.0,
        actual_landed_cost_markup_factor=1.25,
        actual_landed_cost_calculated_at=now_utc,
        dossier_exported_at=now_utc,
        dossier_exported_by="admin_d01",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    db.add(
        CustomsClearanceRecord(
            import_file_id=imp.import_file_id,
            clearance_code=f"CLR-REC-{imp.import_file_id}",
            status="Final Release Granted",
            release_permit_no="REL-D01-01",
            duty_paid_amount=10000.0,
            is_active=True,
        )
    )
    db.add(
        WarehouseReceivingRecord(
            import_file_id=imp.import_file_id,
            grn_code=f"GRN-D01-{imp.import_file_id}",
            warehouse_name="Main Warehouse",
            quarantine_lock_active=False,
            is_active=True,
        )
    )
    db.add(
        LandedCostSettlementRecord(
            import_file_id=imp.import_file_id,
            settlement_code=f"LCS-D01-{imp.import_file_id}",
            total_landed_cost_egp=125000.0,
            average_markup_factor=1.25,
            status="Approved",
            is_active=True,
        )
    )
    db.commit()
    db.refresh(imp)
    return imp


# ── 1. CRUD, Percentage Sum <= 100, CUSTOM_DATE, Spoofing, Audit, RBAC ──────


def test_installment_crud_rbac_audit_and_spoof_protection(env):
    client: TestClient = env["client"]
    db = env["db"]
    tokens = env["tokens"]

    po = _create_po(db, env, po_number="PO-D01-CRUD", qty=10, unit_price=100)  # total = 1000 USD

    # AUDITOR_VIEWER can view, cannot mutate
    r_view = client.get(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        headers=_hdr(tokens["viewer_d01"]),
    )
    assert r_view.status_code == 200
    assert r_view.json()["items"] == []

    r_viewer_post = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "Advance",
            "percentage": 30,
            "trigger_event": "PO_CONFIRMED",
            "due_days": 0,
        },
        headers=_hdr(tokens["viewer_d01"]),
    )
    assert r_viewer_post.status_code == 403

    # CUSTOM_DATE without fixed_due_date -> 422 PO_INSTALLMENT_CUSTOM_DATE_REQUIRED
    r_bad_custom = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "Bad Custom",
            "percentage": 30,
            "trigger_event": "CUSTOM_DATE",
            "due_days": 0,
        },
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_bad_custom.status_code == 422
    assert r_bad_custom.json()["detail"]["code"] == "PO_INSTALLMENT_CUSTOM_DATE_REQUIRED"

    # Non-CUSTOM_DATE with fixed_due_date -> 422 PO_INSTALLMENT_CUSTOM_DATE_FORBIDDEN
    r_bad_fixed = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "Bad Fixed",
            "percentage": 30,
            "trigger_event": "PO_CONFIRMED",
            "due_days": 7,
            "fixed_due_date": "2026-12-31",
        },
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_bad_fixed.status_code == 422
    assert r_bad_fixed.json()["detail"]["code"] == "PO_INSTALLMENT_CUSTOM_DATE_FORBIDDEN"

    # Create first installment (30%) by finance_d01; spoofed created_by must be ignored
    r1 = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "30% Advance",
            "percentage": 30,
            "trigger_event": "PO_CONFIRMED",
            "due_days": 5,
            "created_by": "spoofed_hacker",
            "updated_by": "spoofed_hacker",
        },
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r1.status_code == 201
    inst1 = r1.json()
    assert inst1["amount_fx"] == 300.0
    assert inst1["currency_code"] == "USD"
    assert inst1["created_by"] == "finance_d01"
    assert inst1["updated_by"] == "finance_d01"
    assert inst1["computed_due_date"] is None  # PO still DRAFT, never fabricated

    # Exceeding 100% (30 + 80 = 110) -> 422 PO_INSTALLMENT_PERCENTAGE_EXCEEDED
    r_over_pct = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "80% Balance",
            "percentage": 80,
            "trigger_event": "BILL_OF_LADING",
            "due_days": 14,
        },
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_over_pct.status_code == 422
    assert r_over_pct.json()["detail"]["code"] == "PO_INSTALLMENT_PERCENTAGE_EXCEEDED"

    # Add second installment (70% CUSTOM_DATE) -> succeeds (sum = 100%)
    fixed_dt = (date.today() + timedelta(days=10)).isoformat()
    r2 = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={
            "label": "70% Custom",
            "percentage": 70,
            "trigger_event": "CUSTOM_DATE",
            "due_days": 2,
            "fixed_due_date": fixed_dt,
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r2.status_code == 201
    inst2 = r2.json()
    assert inst2["amount_fx"] == 700.0
    assert inst2["computed_due_date"] == (date.today() + timedelta(days=12)).isoformat()

    # Summary check
    r_list = client.get(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_list.status_code == 200
    summary = r_list.json()["summary"]
    assert summary["total_percentage"] == 100.0
    assert summary["total_scheduled_fx"] == 1000.0
    assert summary["total_paid_fx"] == 0.0
    assert summary["open_balance_fx"] == 1000.0

    # Waiver RBAC: logistics_d01 lacks financial_approval.approve -> 403
    r_waive_forbidden = client.post(
        f"/api/v1/po-installments/{inst2['installment_id']}/waive",
        json={"reason": "Supplier discount"},
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_waive_forbidden.status_code == 403

    # Waiver empty reason -> 422 PO_INSTALLMENT_WAIVE_REASON_REQUIRED
    r_waive_empty = client.post(
        f"/api/v1/po-installments/{inst2['installment_id']}/waive",
        json={"reason": "   "},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_waive_empty.status_code == 422
    assert r_waive_empty.json()["detail"]["code"] == "PO_INSTALLMENT_WAIVE_REASON_REQUIRED"

    # Audit logs written with real actor
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.entity_type == "POPaymentInstallment")
        .order_by(AuditLog.log_id.asc())
        .all()
    )
    assert len(logs) == 2
    assert logs[0].action == "CREATE"
    assert logs[0].performed_by == "finance_d01"
    assert logs[1].performed_by == "logistics_d01"


# ── 2. Event-Linked Due-Date Resolution ──────────────────────────────────────


def test_event_linked_due_date_resolution(env):
    db = env["db"]
    imp = ImportFile(
        import_file_code="IMP-D01-EVT",
        company_id=env["company"].company_id,
        company_name=env["company"].importer_name,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        status="Open",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    po = _create_po(db, env, po_number="PO-D01-EVT", import_file_id=imp.import_file_id)
    po_row = db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po.po_id).first()

    # Before approval: PO_CONFIRMED is None
    assert resolve_trigger_date(db, po_row, "PO_CONFIRMED") is None
    assert resolve_trigger_date(db, po_row, "BILL_OF_LADING") is None
    assert resolve_trigger_date(db, po_row, "ARRIVAL") is None

    # DRAFT -> APPROVED stamps confirmed_at
    updated = PurchaseOrderService(db).update(
        po.po_id,
        PurchaseOrderUpdate(status="APPROVED", version=po.version),
        current_user_name="admin_d01",
    )
    assert updated.confirmed_at is not None
    db.refresh(po_row)
    assert resolve_trigger_date(db, po_row, "PO_CONFIRMED") == updated.confirmed_at.date()
    assert compute_due_date(db, po_row, "PO_CONFIRMED", 7) == updated.confirmed_at.date() + timedelta(days=7)

    # B/L via ShipmentBooking fallback -> then DraftBLReviewSession takes precedence
    bkg = ShipmentBooking(
        booking_code="BKG-D01-01",
        import_file_id=imp.import_file_id,
        shipped_on_board_date=date(2026, 11, 1),
        status="Confirmed",
        is_active=True,
    )
    db.add(bkg)
    db.flush()
    assert resolve_trigger_date(db, po_row, "BILL_OF_LADING") == date(2026, 11, 1)

    bl_sess = DraftBLReviewSession(
        bl_review_code="BLR-D01-01",
        import_file_id=imp.import_file_id,
        po_id=po.po_id,
        bl_issue_date=date(2026, 11, 3),
        status="APPROVED",
        is_active=True,
    )
    db.add(bl_sess)
    db.flush()
    assert resolve_trigger_date(db, po_row, "BILL_OF_LADING") == date(2026, 11, 3)
    assert compute_due_date(db, po_row, "BILL_OF_LADING", 30) == date(2026, 12, 3)

    # ARRIVAL resolution chain: Air -> Customs -> EtaTrackingLog -> Booking.ata
    air = AirShipmentRecord(
        air_record_code="AWB-D01-01",
        import_file_id=imp.import_file_id,
        arrival_date=date(2026, 11, 20),
        is_active=True,
    )
    db.add(air)
    db.flush()
    assert resolve_trigger_date(db, po_row, "ARRIVAL") == date(2026, 11, 20)

    clr = CustomsClearanceRecord(
        clearance_code="CLR-D01-EVT",
        import_file_id=imp.import_file_id,
        port_arrival_date=datetime(2026, 11, 18, 10, 0, tzinfo=timezone.utc),
        is_active=True,
    )
    db.add(clr)
    db.flush()
    assert resolve_trigger_date(db, po_row, "ARRIVAL") == date(2026, 11, 18)

    db.add(
        ShipmentEtaTrackingLog(
            booking_id=bkg.booking_id,
            import_file_id=imp.import_file_id,
            current_eta=datetime(2026, 11, 16, tzinfo=timezone.utc),
            is_ata_confirmed=True,
            confirmed_ata=datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc),
        )
    )
    db.flush()
    assert resolve_trigger_date(db, po_row, "ARRIVAL") == date(2026, 11, 16)

    bkg.ata = datetime(2026, 11, 15, 8, 0, tzinfo=timezone.utc)
    db.flush()
    assert resolve_trigger_date(db, po_row, "ARRIVAL") == date(2026, 11, 15)
    assert compute_due_date(db, po_row, "ARRIVAL", 10) == date(2026, 11, 25)

    # Cancelled booking must be ignored
    bkg.status = "Cancelled"
    db.flush()
    assert resolve_trigger_date(db, po_row, "ARRIVAL") == date(2026, 11, 18)


# ── 3. PO Total Recalc Guard, Soft Delete Guard, CAS & Edit Lock ────────────


def test_po_total_recalc_soft_delete_cas_and_edit_lock(env):
    client: TestClient = env["client"]
    db = env["db"]
    tokens = env["tokens"]

    po = _create_po(db, env, po_number="PO-D01-GUARD", qty=10, unit_price=100)  # 1000
    r_add = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={"label": "50% Adv", "percentage": 50, "trigger_event": "CUSTOM_DATE", "fixed_due_date": "2026-12-30"},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_add.status_code == 201
    inst = r_add.json()  # amount_fx = 500, version = 1

    # Record 300 payment -> PARTIALLY_PAID, version = 2
    r_pay = client.post(
        f"/api/v1/po-installments/{inst['installment_id']}/record-payment",
        json={"amount_fx": 300},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_pay.status_code == 200
    assert r_pay.json()["status"] == "PARTIALLY_PAID"
    assert r_pay.json()["version"] == 2

    # Deleting installment with payment -> 409 PO_INSTALLMENT_DELETE_LOCKED
    r_del_inst = client.delete(
        f"/api/v1/po-installments/{inst['installment_id']}",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_del_inst.status_code == 409
    assert r_del_inst.json()["detail"]["code"] == "PO_INSTALLMENT_DELETE_LOCKED"

    # Deleting PO with paid installment -> 409 PO_HAS_INSTALLMENT_PAYMENTS
    r_del_po = client.delete(
        f"/api/v1/purchase-orders/{po.po_id}",
        headers=_hdr(tokens["admin_d01"]),
    )
    assert r_del_po.status_code == 409
    assert r_del_po.json()["detail"]["code"] == "PO_HAS_INSTALLMENT_PAYMENTS"

    # Replacing schedule without paid installment -> 409 PO_INSTALLMENT_SCHEDULE_LOCKED
    r_sched_fail = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={"installments": [{"label": "New", "percentage": 100, "trigger_event": "PO_CONFIRMED"}]},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_sched_fail.status_code == 409
    assert r_sched_fail.json()["detail"]["code"] == "PO_INSTALLMENT_SCHEDULE_LOCKED"

    # Reducing PO total below paid (e.g., 2 * 100 = 200 < 300 paid) -> 422 PO_INSTALLMENT_TOTAL_BELOW_PAID
    po_fresh = PurchaseOrderService(db).get_by_id(po.po_id)
    line_id = po_fresh.items[0].item_id
    r_po_low = client.put(
        f"/api/v1/purchase-orders/{po.po_id}",
        json={
            "version": po_fresh.version,
            "items": [
                {
                    "item_id": line_id,
                    "item_code": "SOLAR-1",
                    "tariff_id": env["tariff"].tariff_id,
                    "quantity": 2,
                    "unit_price": 100,
                }
            ],
        },
        headers=_hdr(tokens["admin_d01"]),
    )
    assert r_po_low.status_code == 422
    assert r_po_low.json()["detail"]["code"] == "PO_INSTALLMENT_TOTAL_BELOW_PAID"

    # Increasing PO total to 2000 -> installment amount_fx recalculates cleanly to 1000.00
    r_po_high = client.put(
        f"/api/v1/purchase-orders/{po.po_id}",
        json={
            "version": po_fresh.version,
            "items": [
                {
                    "item_id": line_id,
                    "item_code": "SOLAR-1",
                    "tariff_id": env["tariff"].tariff_id,
                    "quantity": 20,
                    "unit_price": 100,
                }
            ],
        },
        headers=_hdr(tokens["admin_d01"]),
    )
    assert r_po_high.status_code == 200
    r_list = client.get(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_list.json()["items"][0]["amount_fx"] == 1000.0
    assert r_list.json()["items"][0]["remaining_amount_fx"] == 700.0

    # Stale expected_version -> 409 ConcurrencyConflictException
    r_stale = client.put(
        f"/api/v1/po-installments/{inst['installment_id']}",
        json={"label": "Stale Edit", "expected_version": 1},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_stale.status_code == 409

    # EditLockEnforcementMiddleware: admin locks po_installments:{id} -> finance gets 423
    acq = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "po_installments", "entity_id": str(inst["installment_id"])},
        headers=_hdr(tokens["admin_d01"]),
    )
    assert acq.status_code == 200
    lock_tok = acq.json()["lock_token"]

    r_locked_put = client.put(
        f"/api/v1/po-installments/{inst['installment_id']}",
        json={"label": "Blocked Edit", "expected_version": 2},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_locked_put.status_code == 423
    assert r_locked_put.json()["detail"]["code"] == "RECORD_LOCKED_BY_ANOTHER_USER"

    # Also test lock on purchase_orders:{po_id} for schedule replace
    acq_po = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "purchase_orders", "entity_id": str(po.po_id)},
        headers=_hdr(tokens["admin_d01"]),
    )
    assert acq_po.status_code == 200
    r_locked_sched = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={"installments": [], "preserve_paid": True},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_locked_sched.status_code == 423

    # Release lock -> admin can update with current version
    client.post(
        "/api/v1/record-locks/release",
        json={
            "entity_type": "po_installments",
            "entity_id": str(inst["installment_id"]),
            "lock_token": lock_tok,
        },
        headers=_hdr(tokens["admin_d01"]),
    )
    r_ok_put = client.put(
        f"/api/v1/po-installments/{inst['installment_id']}",
        json={"label": "Updated Label", "expected_version": 2},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_ok_put.status_code == 200
    assert r_ok_put.json()["label"] == "Updated Label"
    assert r_ok_put.json()["version"] == 3


# ── 4. Payment Recording, PaymentRequest Validation & Overdue Alerts ─────────


def test_payment_recording_and_overdue_alert_lifecycle(env):
    client: TestClient = env["client"]
    db = env["db"]
    tokens = env["tokens"]

    po1 = _create_po(db, env, po_number="PO-D01-PAY1", qty=10, unit_price=100)  # 1000 USD
    po2 = _create_po(db, env, po_number="PO-D01-PAY2", qty=10, unit_price=100, currency_id=env["eur"].currency_id)

    # Create overdue installment (due yesterday)
    yesterday = (date.today() - timedelta(days=3)).isoformat()
    r_inst = client.post(
        f"/api/v1/purchase-orders/{po1.po_id}/installments",
        json={"label": "Overdue Deposit", "percentage": 40, "trigger_event": "CUSTOM_DATE", "fixed_due_date": yesterday},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_inst.status_code == 201
    inst_id = r_inst.json()["installment_id"]

    # GET /api/v1/po-installments/overdue returns it
    r_overdue = client.get(
        "/api/v1/po-installments/overdue",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_overdue.status_code == 200
    assert r_overdue.json()["total"] == 1
    assert r_overdue.json()["items"][0]["installment_id"] == inst_id
    assert r_overdue.json()["items"][0]["days_overdue"] == 3

    # ExpiryCheckerService emits PO_INSTALLMENT_OVERDUE and deduplicates
    created_1 = ExpiryCheckerService(db).check_all_expiries()
    overdue_notifs = [n for n in created_1 if n.category == "PO_INSTALLMENT_OVERDUE"]
    assert len(overdue_notifs) == 1
    assert overdue_notifs[0].target_role == "FINANCE_OFFICER"
    assert overdue_notifs[0].msg_code == "NOTIF_PO_INSTALLMENT_OVERDUE"

    created_2 = ExpiryCheckerService(db).check_all_expiries()
    assert [n for n in created_2 if n.category == "PO_INSTALLMENT_OVERDUE"] == []

    # Payment request validation: wrong PO or wrong currency -> 422 PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH
    pr_wrong_po = PaymentRequestSession(
        payment_code="PAY-D01-WRONG-PO",
        title="Wrong PO",
        po_id=po2.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=400.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Approved",
        is_active=True,
    )
    pr_wrong_curr = PaymentRequestSession(
        payment_code="PAY-D01-WRONG-CURR",
        title="Wrong Currency",
        po_id=po1.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=400.0,
        currency_code="EUR",
        exchange_rate=54.0,
        due_date=date.today(),
        status="Approved",
        is_active=True,
    )
    pr_valid = PaymentRequestSession(
        payment_code="PAY-D01-VALID",
        title="Valid PR",
        po_id=po1.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=400.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Approved",
        is_active=True,
    )
    db.add_all([pr_wrong_po, pr_wrong_curr, pr_valid])
    db.commit()

    for bad_pr in (pr_wrong_po, pr_wrong_curr):
        r_bad_pr = client.post(
            f"/api/v1/po-installments/{inst_id}/record-payment",
            json={"amount_fx": 100, "payment_request_id": bad_pr.payment_id},
            headers=_hdr(tokens["finance_d01"]),
        )
        assert r_bad_pr.status_code == 422
        assert r_bad_pr.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Overpayment guard (> 400.01) -> 422 PO_INSTALLMENT_OVERPAYMENT
    r_overpay = client.post(
        f"/api/v1/po-installments/{inst_id}/record-payment",
        json={"amount_fx": 450},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_overpay.status_code == 422
    assert r_overpay.json()["detail"]["code"] == "PO_INSTALLMENT_OVERPAYMENT"

    # Partial payment (150) -> PARTIALLY_PAID, alert still unread
    r_part = client.post(
        f"/api/v1/po-installments/{inst_id}/record-payment",
        json={"amount_fx": 150, "payment_request_id": pr_valid.payment_id},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_part.status_code == 200
    assert r_part.json()["status"] == "PARTIALLY_PAID"

    # Full settlement (250) -> PAID and marks overdue alert read
    r_full = client.post(
        f"/api/v1/po-installments/{inst_id}/record-payment",
        json={"amount_fx": 250},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_full.status_code == 200
    assert r_full.json()["status"] == "PAID"
    assert r_full.json()["remaining_amount_fx"] == 0.0

    notif = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "POPaymentInstallment",
            SystemNotification.entity_id == inst_id,
            SystemNotification.category == "PO_INSTALLMENT_OVERDUE",
        )
        .first()
    )
    db.refresh(notif)
    assert notif.is_read is True

    # Overdue list is now empty
    r_overdue_after = client.get(
        "/api/v1/po-installments/overdue",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_overdue_after.status_code == 200
    assert r_overdue_after.json()["total"] == 0


# ── 5. File Closure Gate Block & Backward Compatibility ──────────────────────


def test_file_closure_gate_blocks_open_installments_and_allows_legacy_or_settled(env):
    client: TestClient = env["client"]
    db = env["db"]
    tokens = env["tokens"]

    # Case A: Legacy PO with 0 installments -> gate passes
    imp_legacy = _create_closure_ready_file(db, env, code="IMP-D01-LEGACY")
    _create_po(db, env, po_number="PO-D01-LEGACY", import_file_id=imp_legacy.import_file_id)
    pre_legacy = get_closure_precheck_service(db, imp_legacy.import_file_id)
    assert pre_legacy.can_close is True
    assert "po_installments_open" not in pre_legacy.blocking_keys

    # Case B: Linked via ImportFile.po_ids & POShipmentAllocation with open installments -> blocked (not skippable)
    imp = _create_closure_ready_file(db, env, code="IMP-D01-GATE")
    po_via_json = _create_po(db, env, po_number="PO-D01-JSON", import_file_id=None)
    po_via_alloc = _create_po(db, env, po_number="PO-D01-ALLOC", import_file_id=None)

    imp.po_ids = [po_via_json.po_id]
    imp.skipped_stages = ["po_installments_open", "STEP_20", "STEP_21"]  # must NOT skip D01 block
    db.add(
        POShipmentAllocation(
            po_id=po_via_alloc.po_id,
            import_file_id=imp.import_file_id,
            allocated_quantity=5.0,
            allocated_fob_amount=500.0,
            status="IN_TRANSIT",
        )
    )
    db.commit()

    r_i1 = client.post(
        f"/api/v1/purchase-orders/{po_via_json.po_id}/installments",
        json={"label": "Deposit", "percentage": 50, "trigger_event": "PO_CONFIRMED"},
        headers=_hdr(tokens["finance_d01"]),
    )
    r_i2 = client.post(
        f"/api/v1/purchase-orders/{po_via_alloc.po_id}/installments",
        json={"label": "Balance", "percentage": 100, "trigger_event": "ARRIVAL"},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_i1.status_code == 201 and r_i2.status_code == 201
    i1_id = r_i1.json()["installment_id"]
    i2_id = r_i2.json()["installment_id"]

    # Dossier export still works if dossier wasn't exported yet
    imp.dossier_exported_at = None
    db.commit()
    dossier_res = confirm_dossier_export_service(
        db, DossierExportConfirmRequest(import_file_id=imp.import_file_id, export_format="PDF"), trusted=True
    )
    assert dossier_res.success is True

    # Precheck & official close are BLOCKED
    pre_blocked = get_closure_precheck_service(db, imp.import_file_id)
    assert pre_blocked.can_close is False
    assert "po_installments_open" in pre_blocked.blocking_keys

    r_close_blocked = client.post(
        "/api/v1/file-closure/official-close",
        json={"import_file_id": imp.import_file_id},
        headers=_hdr(tokens["admin_d01"]),
    )
    assert r_close_blocked.status_code == 400
    assert r_close_blocked.json()["detail"]["code"] == "FC_CLOSURE_BLOCKED"
    assert "po_installments_open" in r_close_blocked.json()["detail"]["blocking"]

    # Settle i1 by payment, settle i2 by waiver -> closure gate PASSES
    assert (
        client.post(
            f"/api/v1/po-installments/{i1_id}/record-payment",
            json={"amount_fx": 500},
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/po-installments/{i2_id}/waive",
            json={"reason": "Offset against credit note"},
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 200
    )

    pre_ok = get_closure_precheck_service(db, imp.import_file_id)
    assert pre_ok.can_close is True
    assert "po_installments_open" not in pre_ok.blocking_keys

    cert = official_close_import_file_service(
        db, FileClosureCreate(import_file_id=imp.import_file_id), user="admin_d01"
    )
    assert cert.success is True


# ── 6. Alembic Upgrade / Downgrade / Upgrade Roundtrip & DB Check Constraints


def test_alembic_roundtrip_and_check_constraints(tmp_path: Path):
    db_file = tmp_path / "d01_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as seed_db:
        comp = ImportCompany(
            importer_name="Roundtrip Importer",
            address="Cairo",
            country="EG",
            importer_id="I1",
            vat_id="V1",
            registration_number="R1",
            is_active=True,
        )
        supp = Supplier(
            supplier_code="SUP-RT-1",
            company_name="Roundtrip Supplier",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-RT-1",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin",
            is_active=True,
        )
        inco = Incoterm(incoterm_code="FOB", incoterm_name="FOB", is_active=True)
        curr = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        seed_db.add_all([comp, supp, inco, curr])
        seed_db.flush()
        proj = Project(
            project_code="PRJ-RT-1",
            project_name="Roundtrip Proj",
            project_owner="Owner",
            company_id=comp.company_id,
            supplier_id=supp.supplier_id,
            incoterm_id=inco.incoterm_id,
            is_active=True,
        )
        seed_db.add(proj)
        seed_db.flush()
        seed_db.add(
            PurchaseOrder(
                po_number="PO-LEG-1",
                project_id=proj.project_id,
                company_id=comp.company_id,
                supplier_id=supp.supplier_id,
                incoterm_id=inco.incoterm_id,
                currency_id=curr.currency_id,
                exchange_rate=50.0,
                total_amount_fob=1000.0,
                status="DRAFT",
                is_active=True,
            )
        )
        seed_db.commit()

    prev_rev = "c7d0e3f6a8b2"
    target_rev = "d8e1f4a7b9c3"

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS po_payment_installments"))
        if "confirmed_at" in {c["name"] for c in inspect(conn).get_columns("purchase_orders")}:
            conn.execute(text("ALTER TABLE purchase_orders DROP COLUMN confirmed_at"))
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": prev_rev})

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, target_rev)
        insp = inspect(conn)
        assert "po_payment_installments" in insp.get_table_names()
        po_cols = {c["name"] for c in insp.get_columns("purchase_orders")}
        assert "confirmed_at" in po_cols
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == target_rev
        assert conn.execute(text("SELECT COUNT(*) FROM purchase_orders WHERE po_number='PO-LEG-1'")).scalar_one() == 1

        # Verify CHECK constraints reject invalid percentage / trigger_event / status
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO po_payment_installments "
                    "(po_id, sequence_no, label, percentage, amount_fx, paid_amount_fx, currency_code, trigger_event, due_days, status, version, is_active, created_at, updated_at) "
                    "VALUES (1, 1, 'Bad Pct', 0, 0, 0, 'USD', 'PO_CONFIRMED', 0, 'PENDING', 1, 1, '2026-01-01', '2026-01-01')"
                )
            )

        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO po_payment_installments "
                    "(po_id, sequence_no, label, percentage, amount_fx, paid_amount_fx, currency_code, trigger_event, due_days, status, version, is_active, created_at, updated_at) "
                    "VALUES (1, 1, 'Bad Event', 50, 500, 0, 'USD', 'INVALID_EVT', 0, 'PENDING', 1, 1, '2026-01-01', '2026-01-01')"
                )
            )

        command.downgrade(cfg, prev_rev)
        insp = inspect(conn)
        assert "po_payment_installments" not in insp.get_table_names()
        assert "confirmed_at" not in {c["name"] for c in insp.get_columns("purchase_orders")}
        assert conn.execute(text("SELECT COUNT(*) FROM purchase_orders WHERE po_number='PO-LEG-1'")).scalar_one() == 1

        command.upgrade(cfg, target_rev)
        insp = inspect(conn)
        assert "po_payment_installments" in insp.get_table_names()
        assert "confirmed_at" in {c["name"] for c in insp.get_columns("purchase_orders")}
        assert conn.execute(text("SELECT COUNT(*) FROM purchase_orders WHERE po_number='PO-LEG-1'")).scalar_one() == 1

    engine.dispose()


def test_d01_review_hardening_pr_guards_schedule_cas_and_edge_cases(env):
    client: TestClient = env["client"]
    db = env["db"]
    tokens = env["tokens"]

    # Empty-DB / no-overdue safety check
    po_closed_resp = _create_po(db, env, po_number="PO-D01-CLOSED", qty=5.0, unit_price=100.0)
    db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po_closed_resp.po_id).update({"status": "CLOSED"})
    db.commit()
    po_closed = po_closed_resp
    po = _create_po(db, env, po_number="PO-D01-HARDEN", qty=10.0, unit_price=100.0)

    # Strict 100.01% ceiling rejected (100.00% allowed, 50 + 50.01 rejected)
    r_init = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "installments": [
                {"label": "A", "percentage": 50.0, "trigger_event": "PO_CONFIRMED", "due_days": 0},
                {"label": "B", "percentage": 50.0, "trigger_event": "ARRIVAL", "due_days": 0},
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_init.status_code == 200
    i1_id = r_init.json()["items"][0]["installment_id"]
    i2_id = r_init.json()["items"][1]["installment_id"]

    r_10001 = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "installments": [
                {"label": "A", "percentage": 50.0, "trigger_event": "PO_CONFIRMED", "due_days": 0},
                {"label": "B", "percentage": 50.01, "trigger_event": "ARRIVAL", "due_days": 0},
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_10001.status_code == 422
    assert r_10001.json()["detail"]["code"] == "PO_INSTALLMENT_PERCENTAGE_EXCEEDED"

    # Invalid trigger / missing row 404 / non-editable CLOSED PO 409
    assert (
        client.post(
            f"/api/v1/purchase-orders/{po.po_id}/installments",
            json={"label": "Bad", "percentage": 10, "trigger_event": "BOGUS", "due_days": 0},
            headers=_hdr(tokens["logistics_d01"]),
        ).json()["detail"]["code"]
        == "PO_INSTALLMENT_INVALID_TRIGGER_EVENT"
    )
    assert (
        client.put(
            "/api/v1/po-installments/999999",
            json={"label": "Missing"},
            headers=_hdr(tokens["logistics_d01"]),
        ).json()["detail"]["code"]
        == "PO_INSTALLMENT_NOT_FOUND"
    )
    r_closed = client.post(
        f"/api/v1/purchase-orders/{po_closed.po_id}/installments",
        json={"label": "Closed PO", "percentage": 10, "trigger_event": "PO_CONFIRMED", "due_days": 0},
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_closed.status_code == 409
    assert r_closed.json()["detail"]["code"] == "PO_INSTALLMENT_PO_NOT_EDITABLE"

    # Schedule replace guards: foreign/non-existent installment_id -> 404; duplicate id -> 422; stale CAS -> 409
    r_foreign = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "installments": [
                {"installment_id": 999999, "label": "Foreign", "percentage": 50, "trigger_event": "PO_CONFIRMED", "due_days": 0}
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_foreign.status_code == 404
    assert r_foreign.json()["detail"]["code"] == "PO_INSTALLMENT_NOT_FOUND"

    r_dup_id = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "installments": [
                {"installment_id": i1_id, "label": "Dup1", "percentage": 50, "trigger_event": "PO_CONFIRMED", "due_days": 0},
                {"installment_id": i1_id, "label": "Dup2", "percentage": 50, "trigger_event": "ARRIVAL", "due_days": 0},
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_dup_id.status_code == 422

    r_stale_sched = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "installments": [
                {"installment_id": i1_id, "label": "Stale", "percentage": 50, "trigger_event": "PO_CONFIRMED", "due_days": 0, "expected_version": 99}
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_stale_sched.status_code == 409

    # Happy-path DELETE + edit-lock 423 + already-paid 409 + BELOW_PAID 422
    lock_resp = client.post(
        "/api/v1/record-locks/acquire",
        json={"entity_type": "po_installments", "entity_id": str(i2_id)},
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert lock_resp.status_code == 200
    assert (
        client.delete(
            f"/api/v1/po-installments/{i2_id}",
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 423
    )
    client.post(
        "/api/v1/record-locks/release",
        json={"entity_type": "po_installments", "entity_id": str(i2_id), "lock_token": lock_resp.json()["lock_token"]},
        headers=_hdr(tokens["logistics_d01"]),
    )
    r_del = client.delete(
        f"/api/v1/po-installments/{i2_id}",
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_del.status_code == 200
    assert r_del.json()["is_active"] is False

    # Re-add second installment cleanly and test PaymentRequestSession status / cap / overwrite guards
    i2_resp = client.post(
        f"/api/v1/purchase-orders/{po.po_id}/installments",
        json={"label": "Second", "percentage": 50, "trigger_event": "ARRIVAL", "due_days": 0},
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert i2_resp.status_code == 201
    i2_new_id = i2_resp.json()["installment_id"]

    pr_rejected = PaymentRequestSession(
        payment_code="PAY-D01-REJ",
        title="Rejected",
        po_id=po.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=500.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Rejected",
        is_active=True,
    )
    pr_draft = PaymentRequestSession(
        payment_code="PAY-D01-DRAFT",
        title="Draft",
        po_id=po.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=500.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Draft",
        is_active=True,
    )
    pr_small = PaymentRequestSession(
        payment_code="PAY-D01-SMALL",
        title="Small Cap",
        po_id=po.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=300.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Approved",
        is_active=True,
    )
    pr_other_ok = PaymentRequestSession(
        payment_code="PAY-D01-OTHER-OK",
        title="Second Valid",
        po_id=po.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=500.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Paid",
        is_active=True,
    )
    db.add_all([pr_rejected, pr_draft, pr_small, pr_other_ok])
    db.commit()

    # Rejected / Draft PR rejected with 422
    for bad_pr in (pr_rejected, pr_draft):
        r_bad = client.post(
            f"/api/v1/po-installments/{i1_id}/record-payment",
            json={"amount_fx": 100, "payment_request_id": bad_pr.payment_id},
            headers=_hdr(tokens["finance_d01"]),
        )
        assert r_bad.status_code == 422
        assert r_bad.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Pay 250 against pr_small (cap 300) -> 200
    assert (
        client.post(
            f"/api/v1/po-installments/{i1_id}/record-payment",
            json={"amount_fx": 250, "payment_request_id": pr_small.payment_id},
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 200
    )

    # Overwriting payment_request_id on same installment -> 422
    r_overwrite = client.post(
        f"/api/v1/po-installments/{i1_id}/record-payment",
        json={"amount_fx": 50, "payment_request_id": pr_other_ok.payment_id},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_overwrite.status_code == 422
    assert r_overwrite.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Trying to exceed pr_small.requested_amount (250 + 100 > 300) from a second installment -> 422
    r_cap = client.post(
        f"/api/v1/po-installments/{i2_new_id}/record-payment",
        json={"amount_fx": 100, "payment_request_id": pr_small.payment_id},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_cap.status_code == 422
    assert r_cap.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Lowering installment percentage so amount_fx < paid (10% = 100 < 250) -> 422 PO_INSTALLMENT_BELOW_PAID
    r_below = client.put(
        f"/api/v1/po-installments/{i1_id}",
        json={"percentage": 10},
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_below.status_code == 422
    assert r_below.json()["detail"]["code"] == "PO_INSTALLMENT_BELOW_PAID"

    # preserve_paid=True retains paid i1 when replacing i2
    r_pres = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "preserve_paid": True,
            "installments": [
                {"label": "Replaced Remainder", "percentage": 50, "trigger_event": "ARRIVAL", "due_days": 5}
            ],
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_pres.status_code == 200
    assert len(r_pres.json()["items"]) == 2

    # Waive remainder -> 200, then second waive/pay -> 409 PO_INSTALLMENT_ALREADY_PAID
    rem_id = [it["installment_id"] for it in r_pres.json()["items"] if it["installment_id"] != i1_id][0]
    assert (
        client.post(
            f"/api/v1/po-installments/{rem_id}/waive",
            json={"reason": "Commercial discount"},
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 200
    )
    r_again = client.post(
        f"/api/v1/po-installments/{rem_id}/record-payment",
        json={"amount_fx": 50},
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_again.status_code == 409
    assert r_again.json()["detail"]["code"] == "PO_INSTALLMENT_ALREADY_PAID"

    # po_expected_version: stale -> 409 (NOT 500 TypeError!), matching -> 200
    r_po_stale = client.put(
        f"/api/v1/purchase-orders/{po.po_id}/installments/schedule",
        json={
            "po_expected_version": 999,
            "preserve_paid": True,
            "installments": [],
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert r_po_stale.status_code == 409, r_po_stale.text

    # Gap B: subsequent follow-up payment omitting payment_request_id still enforces linked pr_small cap (300)
    r_gap_b = client.post(
        f"/api/v1/po-installments/{i1_id}/record-payment",
        json={"amount_fx": 100},  # current_paid=250 + 100 = 350 > pr_small cap 300!
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_gap_b.status_code == 422
    assert r_gap_b.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Gap A: unlinked prior payment + subsequent payment linking PR also enforces total_paid <= pr.requested_amount
    po_gap = _create_po(db, env, po_number="PO-D01-GAPA", qty=10.0, unit_price=100.0)
    gap_sched = client.put(
        f"/api/v1/purchase-orders/{po_gap.po_id}/installments/schedule",
        json={
            "po_expected_version": po_gap.version,
            "installments": [
                {"label": "Single", "percentage": 100.0, "trigger_event": "PO_CONFIRMED", "due_days": 0}
            ],
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert gap_sched.status_code == 200
    gap_inst_id = gap_sched.json()["items"][0]["installment_id"]
    assert (
        client.post(
            f"/api/v1/po-installments/{gap_inst_id}/record-payment",
            json={"amount_fx": 200},
            headers=_hdr(tokens["finance_d01"]),
        ).status_code
        == 200
    )
    pr_gap_a = PaymentRequestSession(
        payment_code="PAY-D01-GAPA",
        title="Gap A Cap",
        po_id=po_gap.po_id,
        supplier_id=env["supplier"].supplier_id,
        supplier_name=env["supplier"].company_name,
        requested_amount=250.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        status="Approved",
        is_active=True,
    )
    db.add(pr_gap_a)
    db.commit()
    r_gap_a = client.post(
        f"/api/v1/po-installments/{gap_inst_id}/record-payment",
        json={"amount_fx": 100, "payment_request_id": pr_gap_a.payment_id},  # 200 + 100 = 300 > 250!
        headers=_hdr(tokens["finance_d01"]),
    )
    assert r_gap_a.status_code == 422
    assert r_gap_a.json()["detail"]["code"] == "PO_INSTALLMENT_PAYMENT_REQUEST_MISMATCH"

    # Currency change on PO updates installment currency_code cleanly even if po.currency was cached
    po_curr_test = _create_po(db, env, po_number="PO-D01-CURRSYNC", qty=10.0, unit_price=100.0)
    curr_sched = client.put(
        f"/api/v1/purchase-orders/{po_curr_test.po_id}/installments/schedule",
        json={
            "installments": [
                {"label": "Overdue", "percentage": 100.0, "trigger_event": "CUSTOM_DATE", "fixed_due_date": (date.today() - timedelta(days=2)).isoformat(), "due_days": 0}
            ]
        },
        headers=_hdr(tokens["logistics_d01"]),
    )
    assert curr_sched.status_code == 200
    curr_inst_id = curr_sched.json()["items"][0]["installment_id"]
    ExpiryCheckerService(db).check_all_expiries()
    PurchaseOrderService(db).update(
        po_curr_test.po_id,
        PurchaseOrderUpdate(currency_id=env["eur"].currency_id, status="CANCELLED", expected_version=po_curr_test.version),
        current_user_name="admin_d01",
    )
    refreshed_curr_list = client.get(
        f"/api/v1/purchase-orders/{po_curr_test.po_id}/installments",
        headers=_hdr(tokens["finance_d01"]),
    )
    assert refreshed_curr_list.status_code == 200
    assert refreshed_curr_list.json()["items"][0]["currency_code"] == "EUR"
    po_notif = (
        db.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "POPaymentInstallment",
            SystemNotification.entity_id == curr_inst_id,
            SystemNotification.category == "PO_INSTALLMENT_OVERDUE",
        )
        .first()
    )
    assert po_notif is not None
    db.refresh(po_notif)
    assert po_notif.is_read is True


def test_expiry_checker_po_installments_safe_on_empty_db(tmp_path: Path):
    db_file = tmp_path / "empty_d01_expiry.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as empty_db:
        res = ExpiryCheckerService(empty_db).check_all_expiries()
        assert res == []
    engine.dispose()
