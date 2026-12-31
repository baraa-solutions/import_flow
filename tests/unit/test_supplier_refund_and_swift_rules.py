from datetime import date
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4.schemas import BankForm4Create, NafezaTransmissionUpdate
from modules.bank_form4.service import BankForm4Service
from modules.currencies.model import Currency, ExchangeRate
from modules.external_service_providers.model import ExternalServiceProvider
from modules.file_closure.service import get_closure_precheck_service
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_approval.validators import compare_invoice_to_swift
from modules.financial_settlement.service import aggregate_shipment_invoices_service
from modules.import_companies.model import ImportCompany
from modules.import_documentation.schemas import (
    BankingDocumentCreate,
    POReconciliationSessionCreate,
    POReconciliationSessionUpdate,
)
from modules.import_documentation.service import (
    approve_final_invoice_swift_exception_service,
    create_banking_document_service,
    create_po_reconciliation_session_service,
    get_swift_coverage_for_file,
    receive_banking_document_service,
    update_po_reconciliation_session_service,
)
from modules.import_files.model import ImportFile
from modules.supplier_refunds.model import SupplierRefund
from modules.supplier_refunds.schemas import SupplierRefundReceiveUpdate
from modules.supplier_refunds.service import (
    close_supplier_refund_service,
    list_supplier_refunds_service,
    receive_supplier_refund_service,
    request_supplier_refund_service,
    summary_for_file,
)
from modules.users.model import Role, User


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    seed_rbac(session)

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_base_currency=True, is_active=True)
    session.add_all([usd, eur, egp])
    session.commit()
    session.refresh(usd)
    session.refresh(eur)

    session.add_all([
        ExchangeRate(currency_id=usd.currency_id, effective_date=date.today(), commercial_rate=50.0, customs_rate=50.0, is_active=True),
        ExchangeRate(currency_id=eur.currency_id, effective_date=date.today(), commercial_rate=60.0, customs_rate=60.0, is_active=True),
    ])

    bank = ExternalServiceProvider(
        partner_code="BNK-CIB-W11",
        partner_name="Commercial International Bank (CIB)",
        partner_type="Bank",
        is_active=True,
    )
    company = ImportCompany(
        importer_name="Al Sorour Imports",
        vat_id="200183044",
        registration_number="123456",
        address="Cairo",
        country="Egypt",
        importer_id="100200300",
        importer_id_expiry=date(2029, 1, 1),
        vat_id_expiry=date(2029, 1, 1),
        registration_expiry=date(2029, 1, 1),
    )
    session.add_all([bank, company])
    session.commit()
    session.refresh(company)

    imp = ImportFile(
        import_file_code="IMP-2026-W11",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=1,
        supplier_name="Euro Supplier GmbH",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        swift_no="SW-W11-001",
        is_active=True,
    )
    session.add(imp)
    session.commit()
    session.refresh(imp)

    payment = PaymentRequestSession(
        payment_code="PAY-2026-W11",
        title="Supplier advance SWIFT",
        import_file_id=imp.import_file_id,
        supplier_name=imp.supplier_name,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=10000.0,
        currency_code="USD",
        exchange_rate=50.0,
        requested_amount_egp=500000.0,
        due_date=date.today(),
        status="Paid",
        swift_reference_no="SW-W11-001",
        swift_receipt_date=date.today(),
        swift_transferred_amount=10000.0,
        swift_transferred_currency="USD",
        swift_reconciliation_notes="Executing bank in Egypt: Commercial International Bank (CIB) (CIBIEGCX)",
        is_active=True,
    )
    session.add(payment)
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _make_user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password="not-a-real-secret-test-hash",
        full_name=username,
        role=role_code,
        role_id=role.role_id if role else None,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_compare_invoice_to_swift_boundaries():
    # Zero diff
    zero = compare_invoice_to_swift(10000.0, 10000.0)
    assert zero["variance_status"] == "Matched"
    assert zero["has_difference"] is False
    assert zero["is_covered"] is True
    assert zero["exceeds_swift"] is False
    assert zero["difference_amount"] == 0.0
    assert zero["difference_percentage"] == 0.0

    # Small diff (0.5% — previously hidden by 1% tolerance, now strictly flagged)
    small_deficit = compare_invoice_to_swift(10050.0, 10000.0)
    assert small_deficit["variance_status"] == "Deficit"
    assert small_deficit["has_difference"] is True
    assert small_deficit["is_covered"] is False
    assert small_deficit["exceeds_swift"] is True
    assert small_deficit["difference_amount"] == -50.0

    small_surplus = compare_invoice_to_swift(9950.0, 10000.0)
    assert small_surplus["variance_status"] == "Surplus"
    assert small_surplus["has_difference"] is True
    assert small_surplus["is_covered"] is True
    assert small_surplus["exceeds_swift"] is False
    assert small_surplus["difference_amount"] == 50.0

    # 1 cent boundary
    cent_diff = compare_invoice_to_swift(10000.01, 10000.0)
    assert cent_diff["has_difference"] is True
    assert cent_diff["exceeds_swift"] is True

    # Large diff
    large_deficit = compare_invoice_to_swift(15000.0, 10000.0)
    assert large_deficit["variance_status"] == "Deficit"
    assert large_deficit["difference_amount"] == -5000.0
    assert large_deficit["difference_percentage"] == pytest.approx(33.3333, abs=1e-3)


def test_po_reconciliation_zero_small_large_diff_and_exception_approval(db):
    imp = db.query(ImportFile).first()

    # 1. Small diff (0.5% deficit: 10050 vs 10000) MUST block without exception (no 1% tolerance!)
    with pytest.raises(HTTPException) as exc:
        create_po_reconciliation_session_service(
            db,
            POReconciliationSessionCreate(
                import_file_id=imp.import_file_id,
                final_invoice_number="INV-DEF-05",
                total_invoice_amount=10050.0,
                currency="USD",
            ),
            user="uploader",
            can_approve_exception=False,
        )
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_REQUIRED"
    assert exc.value.detail["difference_amount"] == -50.0

    # 2. Providing reason WITHOUT approve permission -> 403
    with pytest.raises(HTTPException) as exc_forb:
        create_po_reconciliation_session_service(
            db,
            POReconciliationSessionCreate(
                import_file_id=imp.import_file_id,
                final_invoice_number="INV-DEF-05",
                total_invoice_amount=10050.0,
                currency="USD",
                swift_exception_reason="Freight add-on approved by finance",
            ),
            user="uploader",
            can_approve_exception=False,
        )
    assert exc_forb.value.status_code == 403
    assert exc_forb.value.detail["code"] == "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_FORBIDDEN"

    # 3. Large surplus (8000 vs 10000) WITH approve permission -> succeeds, records exception & creates DUE refund
    res = create_po_reconciliation_session_service(
        db,
        POReconciliationSessionCreate(
            import_file_id=imp.import_file_id,
            final_invoice_number="INV-SUR-2000",
            total_invoice_amount=8000.0,
            currency="USD",
            swift_exception_reason="Supplier issued credit note for shorted units",
        ),
        user="manager_user",
        can_approve_exception=True,
    )
    assert res.swift_exception_approver == "manager_user"
    assert res.swift_exception_reason == "Supplier issued credit note for shorted units"
    assert res.swift_exception_date == date.today()
    assert res.swift_difference_amount == 2000.0
    assert res.swift_difference_pct == 25.0
    assert res.swift_comparison is not None
    assert res.swift_comparison.exception_approved is True
    assert res.swift_comparison.variance_status == "Surplus"

    refunds = list_supplier_refunds_service(db, import_file_id=imp.import_file_id)
    assert len(refunds) == 1
    assert refunds[0].amount == 2000.0
    assert refunds[0].currency == "USD"
    assert refunds[0].swift_reference_no == "SW-W11-001"
    assert refunds[0].bank_name == "Commercial International Bank (CIB)"
    assert refunds[0].status == "DUE"

    # 4. Changing invoice amount to a different variance (7000) without a new reason blocks even after old exception
    with pytest.raises(HTTPException) as exc_reapprove:
        update_po_reconciliation_session_service(
            db,
            res.session_id,
            POReconciliationSessionUpdate(total_invoice_amount=7000.0, currency="USD"),
            user="uploader",
            can_approve_exception=False,
        )
    assert exc_reapprove.value.status_code == 400
    assert exc_reapprove.value.detail["code"] == "DOC_FINAL_INVOICE_SWIFT_EXCEPTION_REQUIRED"

    # 5. Zero diff update clears exception & closes DUE refund
    matched = update_po_reconciliation_session_service(
        db,
        res.session_id,
        POReconciliationSessionUpdate(total_invoice_amount=10000.0, currency="USD"),
        user="manager_user",
        can_approve_exception=True,
    )
    assert matched.swift_exception_approver is None
    assert matched.swift_comparison.has_difference is False
    assert list_supplier_refunds_service(db, import_file_id=imp.import_file_id) == []


def test_multicurrency_invoice_vs_swift_comparison(db):
    imp = db.query(ImportFile).first()
    # Payment is 12,000 USD (= 600,000 EGP). Invoice is 10,000 EUR (= 600,000 EGP).
    payment = db.query(PaymentRequestSession).first()
    payment.swift_transferred_amount = 12000.0
    payment.swift_transferred_currency = "USD"
    db.commit()

    cov = get_swift_coverage_for_file(db, imp.import_file_id, target_currency="EUR", target_invoice_amount=10000.0)
    assert cov is not None
    assert cov.currency_mismatch is False
    assert cov.total_swift_transferred_amount == 10000.0
    assert cov.has_difference is False
    assert cov.is_fully_covered is True

    # Creating session in EUR 10,000 succeeds with zero difference!
    res = create_po_reconciliation_session_service(
        db,
        POReconciliationSessionCreate(
            import_file_id=imp.import_file_id,
            final_invoice_number="INV-EUR-EQ",
            total_invoice_amount=10000.0,
            currency="EUR",
        ),
        user="uploader",
        can_approve_exception=False,
    )
    assert res.swift_difference_amount == 0.0

    # GBP payment with NO GBP exchange rate -> currency_mismatch blocks without exception
    gbp = Currency(currency_code="GBP", currency_name="Pound Sterling", currency_symbol="£", is_active=True)
    db.add(gbp)
    payment.swift_transferred_currency = "GBP"
    db.commit()

    with pytest.raises(HTTPException) as exc_ccy:
        update_po_reconciliation_session_service(
            db,
            res.session_id,
            POReconciliationSessionUpdate(total_invoice_amount=10000.0, currency="EUR"),
            user="uploader",
            can_approve_exception=False,
        )
    assert exc_ccy.value.status_code == 400
    assert exc_ccy.value.detail["code"] == "DOC_FINAL_INVOICE_CURRENCY_MISMATCH"


def test_form4_invoice_transfer_matching_and_carried_variance(db):
    imp = db.query(ImportFile).first()
    # Unreconciled variance (invoice 9500 vs transfer 10000) -> Form 4 creation blocked unless VALUE_MISMATCH
    imp.estimated_cost = 9500.0
    db.commit()

    f4_svc = BankForm4Service(db)
    with pytest.raises(HTTPException) as exc:
        f4_svc.create_record(
            BankForm4Create(
                import_file_id=imp.import_file_id,
                bank_name="Commercial International Bank (CIB)",
                financing_mode="CAD",
                currency="USD",
                fx_amount=9500.0,
                nafeza_transmission_status="AWAITING_BANK",
            ),
            current_user="ops",
        )
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "FORM4_INVOICE_TRANSFER_MISMATCH"

    # Can log VALUE_MISMATCH record, but cannot transition to ACCEPTED until exception approved
    mismatch_rec = f4_svc.create_record(
        BankForm4Create(
            import_file_id=imp.import_file_id,
            bank_name="Commercial International Bank (CIB)",
            financing_mode="CAD",
            currency="USD",
            fx_amount=9500.0,
            nafeza_transmission_status="VALUE_MISMATCH",
        ),
        current_user="ops",
    )
    with pytest.raises(HTTPException) as exc_acc:
        f4_svc.update_nafeza_transmission(
            mismatch_rec.form4_id,
            NafezaTransmissionUpdate(
                nafeza_transmission_status="ACCEPTED",
                form4_number="F4-BLOCK-1",
                version=mismatch_rec.version,
            ),
            current_user="ops",
        )
    assert exc_acc.value.status_code == 400

    # Approve PO reconciliation session with exception -> variance carried to Form 4!
    create_po_reconciliation_session_service(
        db,
        POReconciliationSessionCreate(
            import_file_id=imp.import_file_id,
            final_invoice_number="INV-9500",
            total_invoice_amount=9500.0,
            currency="USD",
            swift_exception_reason="Discount applied on final shipment",
        ),
        user="approver1",
        can_approve_exception=True,
    )

    from modules.bank_form4.bank_package_service import record_bank_package_override
    from modules.users.model import Role, User

    if not db.query(Role).first():
        seed_rbac(db)
    admin_role = db.query(Role).filter(Role.role_code == "ADMIN").first()
    admin_u = User(
        username="test_pkg_admin",
        email="test_pkg_admin@sorour.test",
        hashed_password="x",
        full_name="Test Admin",
        role="ADMIN",
        role_id=admin_role.role_id if admin_role else None,
        is_active=True,
    )
    db.add(admin_u)
    db.commit()
    db.refresh(admin_u)
    record_bank_package_override(
        db,
        import_file_id=imp.import_file_id,
        reason="Pre-W2.4 legacy test bank package override",
        actor=admin_u,
        user=admin_u.username,
    )

    accepted = f4_svc.update_nafeza_transmission(
        mismatch_rec.form4_id,
        NafezaTransmissionUpdate(
            nafeza_transmission_status="ACCEPTED",
            form4_number="F4-OK-9500",
            version=mismatch_rec.version,
        ),
        current_user="ops",
    )
    assert accepted.nafeza_transmission_status == "ACCEPTED"

    resp = f4_svc.to_response(accepted)
    assert resp.value_match_summary is not None
    assert resp.value_match_summary.status == "VARIANCE_APPROVED"
    assert resp.value_match_summary.invoice_vs_transfer_diff == 500.0
    assert resp.value_match_summary.exception_approved is True
    assert resp.value_match_summary.exception_approver == "approver1"
    assert len(resp.value_match_summary.warnings) >= 1

    # Also test BankingDocumentSession Form 4 value mismatch blocker
    bank = db.query(ExternalServiceProvider).first()
    bdoc = create_banking_document_service(
        db,
        BankingDocumentCreate(
            doc_type="Form 4",
            import_file_id=imp.import_file_id,
            bank_id=bank.provider_id,
            bank_name=bank.partner_name,
            amount=9000.0,  # does not match 9500 final invoice
            currency_code="USD",
            request_date=date.today(),
        ),
        user="tester",
    )
    assert bdoc.swift_coverage is not None
    assert bdoc.swift_coverage.form4_matches_invoice is False
    assert any("قيمة استمارة 4" in b for b in bdoc.blockers)
    with pytest.raises(HTTPException):
        receive_banking_document_service(db, bdoc.bank_doc_id, "F4-BAD-9000", date.today(), user="tester")


def _auth_headers(user: User) -> dict:
    token = create_access_token({"sub": str(user.user_id), "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def test_supplier_refund_lifecycle_rbac_and_settlement_closure_visibility(db, tmp_path, monkeypatch):
    monkeypatch.setattr("modules.supplier_refunds.service.app_base_dir", lambda: tmp_path)
    imp = db.query(ImportFile).first()
    viewer = _make_user(db, "viewer_u", "AUDITOR_VIEWER")
    manager = _make_user(db, "fin_mgr", "FINANCE_OFFICER")
    gm = _make_user(db, "gm_u", "GENERAL_MANAGER")

    # Create overpayment (SWIFT 12,000 vs Invoice 10,000) with approved exception
    payment = db.query(PaymentRequestSession).first()
    payment.swift_transferred_amount = 12000.0
    db.commit()

    # Creation without exception reason blocks
    with pytest.raises(HTTPException):
        create_po_reconciliation_session_service(
            db,
            POReconciliationSessionCreate(
                import_file_id=imp.import_file_id,
                final_invoice_number="INV-10000",
                total_invoice_amount=10000.0,
                currency="USD",
            ),
            user="uploader",
            can_approve_exception=False,
        )

    recon = create_po_reconciliation_session_service(
        db,
        POReconciliationSessionCreate(
            import_file_id=imp.import_file_id,
            final_invoice_number="INV-10000",
            total_invoice_amount=10000.0,
            currency="USD",
            swift_exception_reason="Supplier agreed to refund 2000 USD overpayment",
        ),
        user="fin_mgr",
        can_approve_exception=True,
    )
    assert recon.session_id is not None

    refunds = list_supplier_refunds_service(db, import_file_id=imp.import_file_id)
    assert len(refunds) == 1
    refund_id = refunds[0].refund_id
    assert refunds[0].status == "DUE"
    assert refunds[0].amount == 2000.0

    # Visible in Financial Settlement & File Closure precheck while DUE
    agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
    assert agg.supplier_refunds_open_count == 1
    assert any("SETTLEMENT_SUPPLIER_REFUND_OPEN" == m.code for m in agg.messages)
    assert any(refunds[0].refund_code in w for w in agg.unsettled_warnings)

    precheck = get_closure_precheck_service(db, imp.import_file_id)
    assert precheck.can_close is False
    assert "supplier_refunds_open" in precheck.blocking_keys
    assert precheck.checklist_status["supplier_refunds_settled"] is False
    assert len(precheck.open_supplier_refunds) == 1
    assert any(refunds[0].refund_code in r for r in precheck.blocking_reasons)

    # API & RBAC test via TestClient
    def override_get_db():
        yield db

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(main.app)
        viewer_headers = _auth_headers(viewer)
        manager_headers = _auth_headers(manager)
        gm_headers = _auth_headers(gm)

        # Viewer can check swift-comparison, Form 4 value-match, and list refunds, but cannot request or approve exception
        r_cmp = client.get(
            f"/api/v1/import-documentation/po-reconciliation/swift-comparison/{imp.import_file_id}",
            params={"invoice_amount": 10000.0, "currency": "USD"},
            headers=viewer_headers,
        )
        assert r_cmp.status_code == 200
        assert r_cmp.json()["difference_amount"] == 2000.0
        assert r_cmp.json()["difference_percentage"] == 20.0

        r_f4_match = client.get(
            f"/api/v1/bank-form4/value-match/{imp.import_file_id}",
            params={"fx_amount": 10000.0, "currency": "USD"},
            headers=viewer_headers,
        )
        assert r_f4_match.status_code == 200
        assert r_f4_match.json()["status"] == "VARIANCE_APPROVED"

        r_exc_forbidden = client.post(
            f"/api/v1/import-documentation/po-reconciliation/sessions/{recon.session_id}/swift-exception",
            json={"reason": "Not authorized"},
            headers=viewer_headers,
        )
        assert r_exc_forbidden.status_code == 403

        r_list = client.get(
            "/api/v1/supplier-refunds",
            params={"import_file_id": imp.import_file_id},
            headers=viewer_headers,
        )
        assert r_list.status_code == 200
        assert len(r_list.json()) == 1

        r_req_forbidden = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/request",
            json={"notes": "try"},
            headers=viewer_headers,
        )
        assert r_req_forbidden.status_code == 403

        # General Manager can approve SWIFT exception via dedicated endpoint
        r_exc_ok = client.post(
            f"/api/v1/import-documentation/po-reconciliation/sessions/{recon.session_id}/swift-exception",
            json={"reason": "GM verified supplier credit note"},
            headers=gm_headers,
        )
        assert r_exc_ok.status_code == 200
        assert r_exc_ok.json()["swift_exception_approver"] == "gm_u"

        # Finance Officer can request -> partial receive -> close
        r_req = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/request",
            json={"notes": "Formal SWIFT refund claim sent to CIB"},
            headers=manager_headers,
        )
        assert r_req.status_code == 200
        assert r_req.json()["status"] == "REQUESTED"
        assert r_req.json()["requested_by"] == "fin_mgr"

        # Over-receive rejected
        r_over = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/receive",
            json={"received_amount": 2500.0},
            headers=manager_headers,
        )
        assert r_over.status_code == 400

        # Partial receive -> RECEIVED
        r_part = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/receive",
            json={"received_amount": 1500.0, "close_refund": False, "notes": "First installment"},
            headers=manager_headers,
        )
        assert r_part.status_code == 200
        assert r_part.json()["status"] == "RECEIVED"
        assert r_part.json()["received_amount"] == 1500.0

        # Close without D02 settlement proposal / finance approval must be rejected
        r_close_blocked = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/close",
            json={"notes": "Balance waived per credit memo"},
            headers=manager_headers,
        )
        assert r_close_blocked.status_code == 422
        assert r_close_blocked.json()["detail"]["code"] == "SUPPLIER_REFUND_SETTLEMENT_REQUIRED"

        # Still open in Financial Settlement & File Closure precheck
        agg_mid = aggregate_shipment_invoices_service(db, imp.import_file_id)
        assert agg_mid.supplier_refunds_open_count == 1
        precheck_mid = get_closure_precheck_service(db, imp.import_file_id)
        assert precheck_mid.checklist_status["supplier_refunds_settled"] is False
        assert len(precheck_mid.open_supplier_refunds) == 1

        # Complete proper D02 flow: upload evidence + propose as fin_mgr, approve as gm_u (SoD)
        r_up = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/attachment",
            files={"file": ("swift_refund.pdf", b"%PDF-1.4\nok", "application/pdf")},
            headers=manager_headers,
        )
        assert r_up.status_code == 200
        r_prop = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/propose-settlement",
            json={"settlement_type": "REFUND", "expected_version": r_up.json()["version"]},
            headers=manager_headers,
        )
        assert r_prop.status_code == 200
        r_close = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/approve-settlement",
            json={"notes": "Approved after bank verification", "expected_version": r_prop.json()["version"]},
            headers=gm_headers,
        )
        assert r_close.status_code == 200
        assert r_close.json()["status"] == "CLOSED"
        assert r_close.json()["closed_date"] is not None

        # Cannot request after CLOSED
        r_again = client.post(
            f"/api/v1/supplier-refunds/{refund_id}/request",
            json={},
            headers=manager_headers,
        )
        assert r_again.status_code == 400
        assert r_again.json()["detail"]["code"] == "REFUND_STATUS_INVALID"
    finally:
        main.app.dependency_overrides.clear()

    # Once CLOSED, Financial Settlement & Closure show zero open refunds
    agg_after = aggregate_shipment_invoices_service(db, imp.import_file_id)
    assert agg_after.supplier_refunds_open_count == 0
    precheck_after = get_closure_precheck_service(db, imp.import_file_id)
    assert precheck_after.checklist_status["supplier_refunds_settled"] is True
    assert precheck_after.open_supplier_refunds == []
