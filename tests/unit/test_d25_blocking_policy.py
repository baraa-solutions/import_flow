"""
Comprehensive tests for Batch 6 Stage 2 — D25:
Blocking Policy (actual events ALWAYS recordable vs gated actions with audited manager override
+ atomic completion SmartTask, keeping D01 po_installments_open hard non-overridable).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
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
from modules.cargo_shipping.schemas import ContainerLoadingTrackingUpdate
from modules.cargo_shipping.service import update_container_loading_tracking_service
from modules.cargo_shipping.model import CargoShippingRecord
from modules.currencies.model import Currency
from modules.customs_clearance.schemas import (
    CustomsBrokerAuthorizationSubmit,
    CustomsInspectionSamplingSubmit,
)
from modules.customs_clearance.service import record_customs_inspection_sampling_service
from modules.external_service_providers.model import ExternalServiceProvider
from modules.file_closure.schemas import FileClosureCreate
from modules.file_closure.service import close_import_file_service
from modules.financial_approval.model import PaymentRequestSession
from modules.freight_booking.model import ShipmentBooking
from modules.freight_booking.schemas import ConfirmAtaRequest
from modules.freight_booking.service import confirm_ata_service
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import (
    ActionBlockOverride,
    DocumentReadinessClearance,
)
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import POPaymentInstallment, PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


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
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _create_user(db, username: str, role_code: str) -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_file_with_blocked_clearance(db, code: str = "IMP-D25-001"):
    ccy = db.query(Currency).filter_by(currency_code="USD").first()
    if ccy is None:
        ccy = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        db.add(ccy)
        db.flush()
    company = ImportCompany(
        importer_name="Sorour Co",
        address="Cairo, Egypt",
        country="Egypt",
        vat_id="111222333",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code=f"SUP-{code}",
        company_name="Test Supplier",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id=f"EX-{code}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin, Germany",
        is_active=True,
    )
    broker = ExternalServiceProvider(
        partner_code=f"BRK-{code}",
        partner_name="Alex Broker",
        partner_type="Customs Broker",
        is_active=True,
    )
    db.add_all([company, supplier, broker])
    db.flush()

    imp_file = ImportFile(
        import_file_code=code,
        custom_file_number=code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        status="Active",
        is_active=True,
    )
    db.add(imp_file)
    db.flush()

    clearance = DocumentReadinessClearance(
        clearance_code=f"DRC-BLK-{imp_file.import_file_id}",
        import_file_id=imp_file.import_file_id,
        status="BLOCKED",
        is_exception=False,
        is_active=True,
    )
    db.add(clearance)
    db.commit()
    db.refresh(imp_file)
    return imp_file, broker, ccy


def test_d25_actual_events_always_unblocked_even_when_readiness_blocked(db_session):
    imp_file, _broker, _ccy = _seed_file_with_blocked_clearance(db_session, "IMP-D25-EVENTS")

    # 1. Container loading tracking succeeds
    cargo = CargoShippingRecord(
        cargo_shipping_code="CS-D25-1",
        import_file_id=imp_file.import_file_id,
        containers_loading_data=[{"container_no": "MSKU1234567", "container_type": "40HC"}],
        status="Cargo Ready",
        is_active=True,
    )
    db_session.add(cargo)
    db_session.commit()
    updated_cargo = update_container_loading_tracking_service(
        db_session,
        cargo.cargo_shipping_id,
        "MSKU1234567",
        ContainerLoadingTrackingUpdate(
            container_no="MSKU1234567",
            loading_start_at=(datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(),
            loading_end_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        ),
        user="operator",
    )
    assert updated_cargo.cargo_shipping_id == cargo.cargo_shipping_id

    # 2. ATA confirmation succeeds
    booking = ShipmentBooking(
        booking_code="BK-D25-1",
        import_file_id=imp_file.import_file_id,
        booking_confirmation_no="CONF-D25-1",
        vessel_name="MSC Test",
        status="Confirmed",
        is_active=True,
    )
    db_session.add(booking)
    db_session.commit()
    ata_res = confirm_ata_service(
        db_session,
        booking.booking_id,
        ConfirmAtaRequest(confirmed_ata=datetime.now(timezone.utc)),
        user="operator",
    )
    assert ata_res.is_ata_confirmed is True

    # 3. Physical inspection & sampling succeeds even without Form 4 / approved readiness
    insp = record_customs_inspection_sampling_service(
        db_session,
        CustomsInspectionSamplingSubmit(
            import_file_id=imp_file.import_file_id,
            inspection_result="Conformity Passed",
            is_sample_drawn=False,
        ),
        user="customs_officer",
    )
    assert insp.inspection_result == "Conformity Passed"


def test_d25_start_clearance_and_approve_payment_block_and_override(client, db_session):
    imp_file, broker, ccy = _seed_file_with_blocked_clearance(db_session, "IMP-D25-GATE")
    admin = _create_user(db_session, "d25_admin", "ADMIN")
    customs_officer = _create_user(db_session, "d25_customs", "CUSTOMS_OFFICER")
    finance_officer = _create_user(db_session, "d25_finance", "FINANCE_OFFICER")

    # START_CLEARANCE: blocked (409) without override
    blk = client.post(
        "/api/v1/customs-clearance/authorize-broker",
        json={
            "import_file_id": imp_file.import_file_id,
            "broker_id": broker.provider_id,
            "delegation_number": "DEL-9999",
        },
        headers=_auth_header(customs_officer),
    )
    assert blk.status_code == 409
    assert blk.json()["detail"]["code"] == "D25_ACTION_BLOCKED_BY_POLICY"

    # Non-manager override -> 403
    denied = client.post(
        "/api/v1/customs-clearance/authorize-broker",
        json={
            "import_file_id": imp_file.import_file_id,
            "broker_id": broker.provider_id,
            "delegation_number": "DEL-9999",
            "manager_override": True,
            "override_reason": "Attempting unauthorized override",
        },
        headers=_auth_header(customs_officer),
    )
    assert denied.status_code == 403

    # Manager override with short reason -> 422
    short_r = client.post(
        "/api/v1/customs-clearance/authorize-broker",
        json={
            "import_file_id": imp_file.import_file_id,
            "broker_id": broker.provider_id,
            "delegation_number": "DEL-9999",
            "manager_override": True,
            "override_reason": "no",
        },
        headers=_auth_header(admin),
    )
    assert short_r.status_code == 422

    # Manager override succeeds and atomically creates SmartTask + ActionBlockOverride + AuditLog
    ok = client.post(
        "/api/v1/customs-clearance/authorize-broker",
        json={
            "import_file_id": imp_file.import_file_id,
            "broker_id": broker.provider_id,
            "delegation_number": "DEL-9999",
            "manager_override": True,
            "override_reason": "Approved to start broker setup while EUR.1 arrives",
            "follow_up_owner": "ops_lead",
        },
        headers=_auth_header(admin),
    )
    assert ok.status_code == 200, ok.text

    ov = db_session.query(ActionBlockOverride).filter_by(
        import_file_id=imp_file.import_file_id,
        action_type="START_CLEARANCE",
    ).one()
    task = db_session.query(SmartTask).filter_by(task_id=ov.follow_up_task_id).one()
    assert task.execution_kind == "INTERNAL"
    assert task.evidence_required is True
    assert task.assigned_user == "ops_lead"
    assert db_session.query(AuditLog).filter_by(
        import_file_id=imp_file.import_file_id,
        action="ACTION_BLOCK_OVERRIDDEN",
    ).first() is not None

    # APPROVE_PAYMENT: blocked (409) without override, 403 for finance non-manager, succeeds for admin override
    pay = PaymentRequestSession(
        payment_code="PAY-D25-1",
        title="D25 Advance Payment Test",
        import_file_id=imp_file.import_file_id,
        supplier_name="Test Supplier",
        payment_type="Advance Payment",
        requested_amount=1000.0,
        currency_code=ccy.currency_code,
        exchange_rate=50.0,
        requested_amount_egp=50000.0,
        due_date=date.today() + timedelta(days=7),
        status="Pending Approval",
        is_active=True,
    )
    db_session.add(pay)
    db_session.commit()
    db_session.refresh(pay)

    assert client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        headers=_auth_header(finance_officer),
    ).status_code == 409

    assert client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        json={"manager_override": True, "override_reason": "Finance tries override"},
        headers=_auth_header(finance_officer),
    ).status_code == 403

    pay_ok = client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        json={"manager_override": True, "override_reason": "GM urgent supplier payment authorization"},
        headers=_auth_header(admin),
    )
    assert pay_ok.status_code == 200, pay_ok.text
    assert pay_ok.json()["status"] == "Approved"

    # GET /action-block-overrides/{import_file_id} returns both overrides (404 on missing file)
    assert client.get(
        "/api/v1/import-documentation/action-block-overrides/999999",
        headers=_auth_header(admin),
    ).status_code == 404
    listed = client.get(
        f"/api/v1/import-documentation/action-block-overrides/{imp_file.import_file_id}",
        headers=_auth_header(admin),
    )
    assert listed.status_code == 200
    assert {r["action_type"] for r in listed.json()} == {"START_CLEARANCE", "APPROVE_PAYMENT"}


def test_d25_close_file_override_and_d01_hard_non_overridable(db_session):
    from modules.incoterms.model import Incoterm
    from modules.projects.model import Project

    imp_file, _broker, ccy = _seed_file_with_blocked_clearance(db_session, "IMP-D25-CLOSE")
    admin = _create_user(db_session, "d25_close_admin", "ADMIN")
    gm = _create_user(db_session, "d25_close_gm", "GENERAL_MANAGER")

    incoterm = db_session.query(Incoterm).first()
    if incoterm is None:
        incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
        db_session.add(incoterm)
        db_session.flush()
    project = db_session.query(Project).first()
    if project is None:
        project = Project(
            project_code="PRJ-D25",
            project_name="D25 Test Project",
            project_owner="admin",
            company_id=imp_file.company_id,
            supplier_id=imp_file.supplier_id,
            incoterm_id=incoterm.incoterm_id,
            is_active=True,
        )
        db_session.add(project)
        db_session.flush()

    # 1. Create open PO installment (D01) -> MUST STAY HARD NON-OVERRIDABLE even with manager_override=True!
    po = PurchaseOrder(
        po_number="PO-D25-1",
        import_file_id=imp_file.import_file_id,
        project_id=project.project_id,
        supplier_id=imp_file.supplier_id,
        company_id=imp_file.company_id,
        incoterm_id=incoterm.incoterm_id,
        currency_id=ccy.currency_id,
        total_amount_fob=10000.0,
        status="Confirmed",
        is_active=True,
    )
    db_session.add(po)
    db_session.flush()
    inst = POPaymentInstallment(
        po_id=po.po_id,
        sequence_no=1,
        label="Advance 50%",
        percentage=50.0,
        amount_fx=5000.0,
        paid_amount_fx=0.0,
        currency_code="USD",
        trigger_event="CUSTOM_DATE",
        fixed_due_date=date.today() + timedelta(days=15),
        status="PENDING",
        is_active=True,
    )
    db_session.add(inst)
    db_session.commit()

    with pytest.raises(Exception) as exc_info:
        close_import_file_service(
            db_session,
            FileClosureCreate(
                import_file_id=imp_file.import_file_id,
                manager_override=True,
                override_reason="Trying to bypass D01 open installment",
            ),
            user=admin.username,
            actor=admin,
        )
    assert "po_installments_open" in str(exc_info.value)

    # 2. Settle the D01 installment -> now remaining non-D01 closure gaps CAN be overridden by manager!
    inst.status = "PAID"
    inst.paid_amount_fx = 5000.0
    db_session.commit()

    closed = close_import_file_service(
        db_session,
        FileClosureCreate(
            import_file_id=imp_file.import_file_id,
            manager_override=True,
            override_reason="Closing file with pending GRN & dossier completion task",
        ),
        user=gm.username,
        actor=gm,
    )
    assert closed.status == "Closed With Pending Items"
    ov = db_session.query(ActionBlockOverride).filter_by(
        import_file_id=imp_file.import_file_id,
        action_type="CLOSE_FILE",
    ).one()
    task = db_session.query(SmartTask).filter_by(task_id=ov.follow_up_task_id).one()
    assert task.execution_kind == "INTERNAL"
    assert task.evidence_required is True


def test_d25_evaluate_readonly_stale_clearance_blocks_and_strict_bool(client, db_session):
    from modules.import_documentation.readiness_clearance_service import evaluate_document_readiness
    from modules.supplier_invoices.model import SupplierInvoice

    imp_file, broker, ccy = _seed_file_with_blocked_clearance(db_session, "IMP-D25-STALE")
    admin = _create_user(db_session, "d25_stale_admin", "ADMIN")
    finance = _create_user(db_session, "d25_stale_fin", "FINANCE_OFFICER")

    # 1. POST /action-block-overrides/evaluate with manager_override=True is STRICTLY READ-ONLY
    ev = client.post(
        "/api/v1/import-documentation/action-block-overrides/evaluate",
        json={
            "import_file_id": imp_file.import_file_id,
            "action_type": "START_CLEARANCE",
            "manager_override": True,
            "override_reason": "Should NOT create override or task",
        },
        headers=_auth_header(admin),
    )
    assert ev.status_code == 200, ev.text
    assert ev.json()["allowed"] is False
    assert db_session.query(ActionBlockOverride).filter_by(import_file_id=imp_file.import_file_id).count() == 0
    assert db_session.query(SmartTask).filter_by(import_file_id=imp_file.import_file_id).count() == 0
    assert db_session.query(AuditLog).filter_by(
        import_file_id=imp_file.import_file_id,
        action="ACTION_BLOCK_OVERRIDDEN",
    ).count() == 0

    # 2. String "false" on manager_override MUST NOT be coerced to True
    pay = PaymentRequestSession(
        payment_code="PAY-D25-BOOL",
        title="Bool Check Payment",
        import_file_id=imp_file.import_file_id,
        supplier_name="Test Supplier",
        payment_type="Advance Payment",
        requested_amount=500.0,
        currency_code=ccy.currency_code,
        exchange_rate=50.0,
        requested_amount_egp=25000.0,
        due_date=date.today() + timedelta(days=7),
        status="Pending Approval",
        is_active=True,
    )
    db_session.add(pay)
    db_session.commit()
    db_session.refresh(pay)

    r_false = client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        json={"manager_override": "false", "override_reason": "Should remain blocked"},
        headers=_auth_header(finance),
    )
    assert r_false.status_code == 409
    assert r_false.json()["detail"]["code"] == "D25_ACTION_BLOCKED_BY_POLICY"

    # 3. Stale ISSUED clearance (fingerprint mismatch after direct SupplierInvoice insert without revoke)
    #    MUST block both START_CLEARANCE and APPROVE_PAYMENT with 409!
    db_session.query(DocumentReadinessClearance).filter_by(import_file_id=imp_file.import_file_id).delete()
    db_session.commit()
    fp_before = evaluate_document_readiness(db_session, imp_file.import_file_id)["source_version_fingerprint"]
    db_session.add(
        DocumentReadinessClearance(
            clearance_code="DRC-ISSUED-STALE",
            import_file_id=imp_file.import_file_id,
            status="ISSUED",
            is_exception=False,
            source_version_fingerprint=fp_before,
            is_active=True,
        )
    )
    # Direct DB mutation bypassing invalidation hooks
    db_session.add(
        SupplierInvoice(
            supplier_id=imp_file.supplier_id,
            import_file_id=imp_file.import_file_id,
            invoice_role="COMMERCIAL",
            invoice_number="INV-STALE-1",
            normalized_invoice_number="INVSTALE1",
            currency_code="USD",
            data_completeness="HEADER_DRAFT",
            approval_status="DRAFT",
            is_active=True,
        )
    )
    db_session.commit()

    stale_sc = client.post(
        "/api/v1/customs-clearance/authorize-broker",
        json={
            "import_file_id": imp_file.import_file_id,
            "broker_id": broker.provider_id,
            "delegation_number": "DEL-STALE",
        },
        headers=_auth_header(admin),
    )
    assert stale_sc.status_code == 409
    assert "STALE" in str(stale_sc.json()["detail"])

    stale_pay = client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        headers=_auth_header(admin),
    )
    assert stale_pay.status_code == 409
    assert "STALE" in str(stale_pay.json()["detail"])

    # 4. Valid non-stale EXCEPTION_ISSUED clearance reports allowed=True in read-only /evaluate
    db_session.query(DocumentReadinessClearance).filter_by(import_file_id=imp_file.import_file_id).delete()
    db_session.commit()
    fp_now = evaluate_document_readiness(db_session, imp_file.import_file_id)["source_version_fingerprint"]
    db_session.add(
        DocumentReadinessClearance(
            clearance_code="DRC-EXC-VALID",
            import_file_id=imp_file.import_file_id,
            status="EXCEPTION_ISSUED",
            is_exception=True,
            exception_reason="Dual-manager approved exception",
            approved_by_1="admin",
            approved_by_2="gm_user",
            source_version_fingerprint=fp_now,
            is_active=True,
        )
    )
    db_session.commit()
    ev_exc = client.post(
        "/api/v1/import-documentation/action-block-overrides/evaluate",
        json={
            "import_file_id": imp_file.import_file_id,
            "action_type": "START_CLEARANCE",
        },
        headers=_auth_header(admin),
    )
    assert ev_exc.status_code == 200, ev_exc.text
    assert ev_exc.json()["allowed"] is True
    assert ev_exc.json()["blocking_reasons"] == []

