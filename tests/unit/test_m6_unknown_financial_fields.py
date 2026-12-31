"""Regression tests for M6 (F32:18 / OWN-04):
Reject unknown financial fields with HTTP 422 instead of silently dropping them.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.currencies import service as currency_service
from modules.currencies.model import Currency
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_approval.schemas import PaymentApprovalRequest
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import ExpenseInvoiceSchema
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from modules.users.model import Role, User


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    seed_rbac(session)
    currency_service.clear_currency_cache()
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        currency_service.clear_currency_cache()
        invalidate_permission_cache()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db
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


def _seed_import_file(db, code: str = "IMP-M6-001", incoterm: str = "FOB") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Delta Importer",
        supplier_name="Global Exporter",
        incoterm_code=incoterm,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _base_item() -> dict:
    return {
        "item_code": "ITM-001",
        "item_name": "Industrial Valve",
        "qty": 10.0,
        "gross_weight_kg": 100.0,
        "cbm": 1.0,
        "fob_unit_egp": 1000.0,
        "fob_total_egp": 10000.0,
    }


def _base_expense(invoice_no: str = "INV-M6-1", amount: float = 2000.0, **extra) -> dict:
    row = {
        "invoice_no": invoice_no,
        "category": "Freight",
        "provider_name": "Carrier Co",
        "currency": "EGP",
        "amount_fx": amount,
        "exchange_rate": 1.0,
        "amount_egp": amount,
        "allocation_rule": "Value-Based",
    }
    row.update(extra)
    return row


def _seed_payment_request(db, code: str = "PAY-M6-001") -> PaymentRequestSession:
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
    db.add_all([company, supplier])
    db.flush()
    imp = ImportFile(
        import_file_code=f"IMP-{code}",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        incoterm_code="FOB",
        is_active=True,
    )
    db.add(imp)
    db.flush()
    pay = PaymentRequestSession(
        payment_code=code,
        title="M6 Test Payment",
        import_file_id=imp.import_file_id,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        payment_type="ADVANCE_PAYMENT",
        requested_amount=1000.0,
        requested_amount_egp=50000.0,
        currency_code="USD",
        exchange_rate=50.0,
        due_date=date.today(),
        request_date=date.today(),
        status="Pending Approval",
        is_active=True,
    )
    db.add(pay)
    db.commit()
    db.refresh(pay)
    return pay


# ── ExpenseInvoiceSchema unit & API tests ─────────────────────────────────────


@pytest.mark.parametrize(
    "bad_extra",
    [
        {"payyer": "Importer"},
        {"amout_egp": 999.0},
        {"unknown_fee": 500.0},
        {"extra_fee_secret": 123.45},
    ],
)
def test_expense_invoice_schema_rejects_unknown_field(bad_extra):
    with pytest.raises(ValidationError) as exc_info:
        ExpenseInvoiceSchema(**_base_expense(**bad_extra))
    errors = exc_info.value.errors()
    assert any(err["type"] == "extra_forbidden" for err in errors), errors


def test_post_settlement_rejects_unknown_expense_field_422(db, client):
    admin = _create_user(db, "m6_admin_post", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-POST-422")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "FOB",
        "expense_invoices": [
            _base_expense("INV-BAD-POST", payyer="Importer", unknown_fee=999.0),
        ],
        "item_landed_costs": [_base_item()],
    }
    resp = client.post("/api/v1/financial-settlement", json=payload, headers=_auth_header(admin))
    assert resp.status_code == 422, resp.text
    err_types = {e.get("type") for e in resp.json().get("detail", [])}
    assert "extra_forbidden" in err_types, resp.text


def test_put_settlement_rejects_unknown_expense_field_422(db, client):
    admin = _create_user(db, "m6_admin_put", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-PUT-422")

    created = client.post(
        "/api/v1/financial-settlement",
        json={
            "import_file_id": imp.import_file_id,
            "incoterm_code": "FOB",
            "expense_invoices": [_base_expense("INV-OK-1", amount=1000.0)],
            "item_landed_costs": [_base_item()],
        },
        headers=_auth_header(admin),
    )
    assert created.status_code == 201, created.text
    s_id = created.json()["settlement_id"]
    ver = created.json()["version"]

    resp = client.put(
        f"/api/v1/financial-settlement/{s_id}",
        json={
            "version": ver,
            "expense_invoices": [_base_expense("INV-OK-1", amount=1000.0, amout_egp=500.0)],
        },
        headers=_auth_header(admin),
    )
    assert resp.status_code == 422, resp.text
    err_types = {e.get("type") for e in resp.json().get("detail", [])}
    assert "extra_forbidden" in err_types, resp.text


def test_put_settlement_allows_all_legitimate_internal_metadata_and_recalc_adj(db, client):
    from modules.external_service_providers.model import ExternalServiceProvider

    admin = _create_user(db, "m6_admin_rt", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-ROUNDTRIP")
    db.add(
        ExternalServiceProvider(
            partner_code="BRK-M6-RT",
            partner_name="Carrier Co",
            partner_type="Customs Broker",
            country="Egypt",
            wht_subject=True,
            is_active=True,
        )
    )
    db.commit()

    stored_metadata_row = _base_expense(
        "INV-META-1",
        amount=4000.0,
        bucket="Clearance & Port",
        source_category="Brokerage",
        category_code="BROKERAGE",
        party_type="BROKER",
        source_module="Clearance Invoice CL-05",
        duty_source="NAFEZA_ACTUAL",
        invoice_code="CL-INV-0001",
        description="Brokerage fee",
        note="Clearance invoice note",
        notes="Original clearance note",
        vat_amount=560.0,
        wht_amount=40.0,
        vat_amount_egp=560.0,
        wht_amount_egp=40.0,
        net_payable_egp=3960.0,
        duty_component="import_duty_amount",
        payer="Importer",
        is_seller_paid=False,
        invoice_date="2026-01-15",
    )
    stored_adj_row = _base_expense(
        "RECALC-ADJ-freight_cost_egp",
        amount=-500.0,
        is_recalc_adjustment=True,
        net_payable_egp=-500.0,
    )

    rec = LandedCostSettlementRecord(
        settlement_code="LCS-2026-M6-RT",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        expense_invoices=[stored_metadata_row, stored_adj_row],
        item_landed_costs=[_base_item()],
        total_fob_egp=10000.0,
        total_expenses_egp=3500.0,
        total_landed_cost_egp=13500.0,
        status="Draft",
        is_active=True,
        accountant_name=admin.username,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    resp = client.put(
        f"/api/v1/financial-settlement/{rec.settlement_id}",
        json={
            "version": rec.version,
            "expense_invoices": [stored_metadata_row, stored_adj_row],
        },
        headers=_auth_header(admin),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["total_expenses_egp"] == 3500.0
    by_no = {r["invoice_no"]: r for r in resp.json()["expense_invoices"]}
    assert by_no["INV-META-1"]["bucket"] == "Clearance & Port"
    assert by_no["INV-META-1"]["source_category"] == "Brokerage"
    assert by_no["INV-META-1"]["category_code"] == "BROKERAGE"
    assert by_no["INV-META-1"]["party_type"] == "BROKER"
    assert by_no["INV-META-1"]["source_module"] == "Clearance Invoice CL-05"
    assert by_no["INV-META-1"]["invoice_code"] == "CL-INV-0001"
    assert by_no["INV-META-1"]["vat_amount"] == 560.0
    assert by_no["INV-META-1"]["wht_amount"] == 40.0
    assert by_no["INV-META-1"]["note"] == "Clearance invoice note"
    assert by_no["INV-META-1"]["duty_source"] == "NAFEZA_ACTUAL"
    assert by_no["INV-META-1"]["notes"] == "Original clearance note"
    assert by_no["INV-META-1"]["description"] == "Brokerage fee"
    assert by_no["RECALC-ADJ-freight_cost_egp"]["is_recalc_adjustment"] is True
    assert by_no["RECALC-ADJ-freight_cost_egp"]["amount_egp"] == -500.0


# ── PaymentApprovalRequest unit & API tests ───────────────────────────────────


# ── Review hardening: backend-owned metadata & tax consistency ────────────────


@pytest.mark.parametrize(
    "bad_note",
    [
        "Auto-fetched from the customs clearance record",
        "auto-fetched fake row",
        "  AUTO-FETCHED spoofing bypass",
    ],
)
def test_expense_invoice_rejects_auto_fetched_note_spoofing(bad_note):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(note=bad_note))


def test_post_and_put_reject_auto_fetched_note_spoofing_422(db, client):
    admin = _create_user(db, "m6_admin_note", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-NOTE-422")

    resp_post = client.post(
        "/api/v1/financial-settlement",
        json={
            "import_file_id": imp.import_file_id,
            "incoterm_code": "FOB",
            "expense_invoices": [_base_expense("INV-SPOOF", note="Auto-fetched from fake source")],
            "item_landed_costs": [_base_item()],
        },
        headers=_auth_header(admin),
    )
    assert resp_post.status_code == 422, resp_post.text

    created = client.post(
        "/api/v1/financial-settlement",
        json={
            "import_file_id": imp.import_file_id,
            "incoterm_code": "FOB",
            "expense_invoices": [_base_expense("INV-LEGIT", amount=1000.0)],
            "item_landed_costs": [_base_item()],
        },
        headers=_auth_header(admin),
    )
    assert created.status_code == 201, created.text
    s_id = created.json()["settlement_id"]
    ver = created.json()["version"]

    resp_put = client.put(
        f"/api/v1/financial-settlement/{s_id}",
        json={
            "version": ver,
            "expense_invoices": [_base_expense("INV-LEGIT", amount=1000.0, note="  auto-fetched spoof")],
        },
        headers=_auth_header(admin),
    )
    assert resp_put.status_code == 422, resp_put.text


@pytest.mark.parametrize("field_name", ["vat_amount", "wht_amount", "vat_amount_egp", "wht_amount_egp"])
@pytest.mark.parametrize("bad_value", [-0.01, float("nan"), float("inf"), float("-inf")])
def test_expense_invoice_rejects_negative_nan_inf_tax_amounts(field_name, bad_value):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(**{field_name: bad_value}))


@pytest.mark.parametrize(
    "conflict_fields",
    [
        {"vat_amount": 100.0, "vat_amount_egp": 200.0},
        {"wht_amount": 10.0, "wht_amount_egp": 50.0},
        {"currency": "USD", "exchange_rate": 50.0, "vat_amount": 10.0, "vat_amount_egp": 123.0},
        {"currency": "USD", "exchange_rate": 50.0, "wht_amount": 2.0, "wht_amount_egp": 77.0},
    ],
)
def test_expense_invoice_rejects_conflicting_tax_fields(conflict_fields):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(**conflict_fields))


@pytest.mark.parametrize(
    "valid_fields",
    [
        {"vat_amount": 560.0},
        {"wht_amount": 40.0},
        {"vat_amount": 560.0, "vat_amount_egp": 560.0},
        {"currency": "USD", "exchange_rate": 50.0, "vat_amount": 10.0, "vat_amount_egp": 500.0},
        {"currency": "USD", "exchange_rate": 50.0, "wht_amount": 20.0, "wht_amount_egp": 20.0},
    ],
)
def test_expense_invoice_accepts_consistent_or_single_tax_fields(valid_fields):
    inv = ExpenseInvoiceSchema(**_base_expense(**valid_fields))
    assert inv.invoice_no == "INV-M6-1"


@pytest.mark.parametrize("bad_source", ["LOCAL_ESTIMATE", "local_estimate", "FAKE_SOURCE", ""])
def test_expense_invoice_rejects_disallowed_or_unknown_duty_source(bad_source):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(duty_source=bad_source))


def test_post_settlement_rejects_local_estimate_duty_source_422(db, client):
    admin = _create_user(db, "m6_admin_ds", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-DS-422")
    resp = client.post(
        "/api/v1/financial-settlement",
        json={
            "import_file_id": imp.import_file_id,
            "incoterm_code": "FOB",
            "expense_invoices": [_base_expense("INV-DS", duty_source="LOCAL_ESTIMATE")],
            "item_landed_costs": [_base_item()],
        },
        headers=_auth_header(admin),
    )
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize("bad_bucket", ["Fake Bucket", "CUSTOMS", "", "freight"])
def test_expense_invoice_rejects_unknown_bucket(bad_bucket):
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense(bucket=bad_bucket))


@pytest.mark.parametrize(
    "valid_bucket",
    [
        "Freight",
        "Insurance",
        "Customs Duty",
        "VAT & Taxes",
        "Clearance & Port",
        "Inland Transport",
        "Demurrage & Storage",
        "Other & Admin",
    ],
)
def test_expense_invoice_accepts_canonical_buckets(valid_bucket):
    inv = ExpenseInvoiceSchema(**_base_expense(bucket=valid_bucket))
    assert inv.bucket == valid_bucket


def test_expense_invoice_rejects_recalc_flag_on_normal_invoice():
    with pytest.raises(ValidationError):
        ExpenseInvoiceSchema(**_base_expense("INV-NORMAL-1", is_recalc_adjustment=True))


def test_post_settlement_rejects_recalc_flag_on_normal_invoice_422(db, client):
    admin = _create_user(db, "m6_admin_recalc", "ADMIN")
    imp = _seed_import_file(db, "IMP-M6-RECALC-422")
    resp = client.post(
        "/api/v1/financial-settlement",
        json={
            "import_file_id": imp.import_file_id,
            "incoterm_code": "FOB",
            "expense_invoices": [_base_expense("INV-NOT-ADJ", is_recalc_adjustment=True)],
            "item_landed_costs": [_base_item()],
        },
        headers=_auth_header(admin),
    )
    assert resp.status_code == 422, resp.text


def test_payment_approval_request_rejects_unknown_field():
    with pytest.raises(ValidationError) as exc_info:
        PaymentApprovalRequest(manager_override=True, override_reason="Valid", mangager_override=True)
    errors = exc_info.value.errors()
    assert any(err["type"] == "extra_forbidden" for err in errors), errors


def test_approve_payment_request_rejects_unknown_field_422(db, client):
    admin = _create_user(db, "m6_admin_pay", "ADMIN")
    pay = _seed_payment_request(db, "PAY-M6-422")

    resp = client.post(
        f"/api/v1/financial-approval/payment-requests/{pay.payment_id}/approve",
        json={"manager_override": True, "override_reason": "Urgent", "unknown_flag": True},
        headers=_auth_header(admin),
    )
    assert resp.status_code == 422, resp.text
    err_types = {e.get("type") for e in resp.json().get("detail", [])}
    assert "extra_forbidden" in err_types, resp.text
