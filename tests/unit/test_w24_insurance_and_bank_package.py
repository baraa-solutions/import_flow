"""
W2.4 Phase 1 Tests:
1. Deferred post-arrival cargo insurance lifecycle (defer -> activate, activate after port arrival + alert).
2. Multi-currency CIF calculation from shipment + missing/zero premium rejection + validated transitions.
3. Bank Package Checklist evaluating CURRENT document versions (W2.7 `is_current == True`),
   reusing W2.3 field comparisons and W1.1 invoice-vs-SWIFT checks without duplication.
4. Form 4 advancement gate blocking incomplete bank packages unless a manager with
   `smart_checklists.override` logs a justified exception in `AuditLog`.
5. RBAC enforcement (`403` for non-managers / lacking permissions, `401` unauthenticated).
6. Isolated temporary-DB Alembic upgrade/downgrade round-trip (`d8f3a1b2c4e5` <-> `e9b4c2d1f0a3`).
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import re
from typing import Optional
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401
from main import app
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4.model import BankForm4Record
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargox.cargox_document_service import CargoXStandardInvoiceService
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_tariff.model import CustomsTariff
from modules.financial_approval.model import PaymentRequestSession
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_documentation import shipment_document_service as _ship_doc_svc
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.vessel_tracking.model import ShipmentVesselTracking, Vessel
from modules.vessel_tracking.service import VesselTrackingService


ACID_W24 = "7595528271020210024"
ARABIC_RE = re.compile("[\u0600-\u06ff]")


@pytest.fixture
def db_session(tmp_path, monkeypatch):
    storage_dir = tmp_path / "import_documents"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(_ship_doc_svc, "STORAGE_DIR", str(storage_dir))

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_rbac(db)
    yield db
    db.close()
    engine.dispose()


@pytest.fixture
def client(db_session, monkeypatch):
    monkeypatch.setattr("modules.auth.permissions.ALLOW_DEV_AUTH_BYPASS", False)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _auth_headers(db, username: str, role_code: str) -> dict:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    assert role is not None, f"Role {role_code} missing from RBAC seed"
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        user = User(
            username=username,
            email=f"{username}@sorour.test",
            hashed_password="hashed-test-password",
            full_name=username,
            role=role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_access_token(
        {"sub": str(user.user_id), "username": user.username, "role": role_code, "tv": user.token_version or 0}
    )
    return {"Authorization": f"Bearer {token}"}


def _seed_currencies(db):
    specs = [
        ("EGP", "Egyptian Pound", "EGP", 1.0),
        ("USD", "US Dollar", "$", 50.0),
        ("EUR", "Euro", "EUR", 55.0),
        ("GBP", "British Pound", "GBP", 64.0),
    ]
    for code, name, sym, rate_val in specs:
        c = db.query(Currency).filter(Currency.currency_code == code).first()
        if not c:
            c = Currency(currency_code=code, currency_name=name, currency_symbol=sym, is_active=True)
            db.add(c)
            db.flush()
        if code != "EGP":
            db.add(
                ExchangeRate(
                    currency_id=c.currency_id,
                    commercial_rate=rate_val,
                    customs_rate=rate_val,
                    effective_date=date.today(),
                )
            )
    db.commit()


def _seed_shipment_file(
    db,
    *,
    import_file_id: int = 1,
    file_code: str = "IMP-2026-W24",
    estimated_cost: float = 40000.0,
    estimated_cost_currency: str = "EUR",
    freight_cost_usd: Optional[float] = 2000.0,
    incoterm_code: str = "FOB",
) -> ImportFile:
    _seed_currencies(db)

    company = db.query(ImportCompany).filter(ImportCompany.company_id == 1).first()
    if not company:
        company = ImportCompany(
            company_id=1,
            importer_name="Delta Sound Electronics Ltd",
            vat_id="123456789",
            registration_number="CR-W24",
            address="",
            country="Egypt",
            importer_id="IMP-W24",
            importer_id_expiry=date(2030, 1, 1),
            vat_id_expiry=date(2030, 1, 1),
            registration_expiry=date(2030, 1, 1),
            is_active=True,
        )
        db.add(company)

    supplier = db.query(Supplier).filter(Supplier.supplier_id == 1).first()
    if not supplier:
        supplier = Supplier(
            supplier_id=1,
            supplier_code="SUP-W24",
            company_name="Global Audio Manufacturing Co.",
            supplier_type="Manufacturer",
            registration_type="VAT",
            foreign_exporter_id="DE812345678",
            foreign_exporter_country="EU",
            foreign_exporter_country_code="EU",
            address="",
            email="export@w24.test",
            is_active=True,
        )
        db.add(supplier)

    imp = ImportFile(
        import_file_id=import_file_id,
        import_file_code=file_code,
        company_id=1,
        company_name="Delta Sound Electronics Ltd",
        supplier_id=1,
        supplier_name="Global Audio Manufacturing Co.",
        po_number=f"PO-W24-{import_file_id}",
        pi_number="PI-W24-001",
        acid_number=ACID_W24,
        bl_number="BL-W24-001",
        booking_no="BK-W24-001",
        vessel_name="ALEXANDRIA STAR",
        incoterm_code=incoterm_code,
        port_of_loading="Shanghai Port",
        port_of_discharge="Alexandria, Egypt",
        hs_code="85182200",
        estimated_cost=estimated_cost,
        estimated_cost_currency=estimated_cost_currency,
        is_active=True,
    )
    db.add(imp)
    db.flush()

    curr_obj = (
        db.query(Currency)
        .filter(Currency.currency_code == estimated_cost_currency)
        .first()
    )
    if freight_cost_usd is not None:
        db.add(
            ShipmentBooking(
                booking_code=f"BKG-{import_file_id}",
                import_file_id=import_file_id,
                bill_of_lading_no="BL-W24-001",
                vessel_name="ALEXANDRIA STAR",
                voyage_number="V2401",
                freight_terms="Freight Collect",
                total_freight_cost_usd=freight_cost_usd,
                status="Confirmed",
                is_active=True,
            )
        )
    db.commit()
    db.refresh(imp)
    return imp


def _add_doc_version(
    db,
    *,
    import_file_id: int,
    doc_code: str,
    doc_name: str,
    version_number: int,
    filename: str,
    content_text: Optional[str] = None,
    content_bytes: Optional[bytes] = None,
    is_current: bool = True,
    doc_status: str = "Approved",
) -> tuple[ShipmentDocumentItem, ShipmentDocumentVersion, Path]:
    doc_item = (
        db.query(ShipmentDocumentItem)
        .filter(
            ShipmentDocumentItem.import_file_id == import_file_id,
            ShipmentDocumentItem.document_code == doc_code,
            ShipmentDocumentItem.is_active == True,
        )
        .first()
    )
    if doc_item is None:
        doc_item = ShipmentDocumentItem(
            document_code=doc_code,
            import_file_id=import_file_id,
            doc_name=doc_name,
            doc_number=f"NUM-{doc_code}",
            status=doc_status,
            is_active=True,
        )
        db.add(doc_item)
        db.flush()
    else:
        doc_item.status = doc_status
        db.query(ShipmentDocumentVersion).filter(
            ShipmentDocumentVersion.document_id == doc_item.document_id
        ).update({"is_current": False})

    os.makedirs(_ship_doc_svc.STORAGE_DIR, exist_ok=True)
    rel_name = f"w24_{uuid.uuid4().hex}_{filename}"
    abs_path = Path(_ship_doc_svc.STORAGE_DIR) / rel_name
    raw_bytes = content_bytes if content_bytes is not None else (content_text or "").encode("utf-8")
    abs_path.write_bytes(raw_bytes)

    ver = ShipmentDocumentVersion(
        document_id=doc_item.document_id,
        version_number=version_number,
        file_name=filename,
        file_path=rel_name,
        file_size_bytes=len(raw_bytes),
        sha256_hash=f"sha256-{doc_code}-v{version_number}-{len(raw_bytes)}",
        is_current=is_current,
        is_active=True,
    )
    db.add(ver)
    db.commit()
    db.refresh(doc_item)
    db.refresh(ver)
    return doc_item, ver, abs_path


def _seed_complete_bank_package(db, *, import_file_id: int = 1) -> list[Path]:
    created_files: list[Path] = []
    imp = db.query(ImportFile).filter(ImportFile.import_file_id == import_file_id).first()
    curr = db.query(Currency).filter(Currency.currency_code == imp.estimated_cost_currency).first()
    po = PurchaseOrder(
        po_number=f"PO-W24-{import_file_id}",
        import_file_id=import_file_id,
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=curr.currency_id,
        total_amount_fob=imp.estimated_cost,
        total_gross_weight_kg=5000.0,
        is_active=True,
    )
    db.add(po)
    db.flush()
    hs_code = imp.hs_code or "85182200"
    tariff = db.query(CustomsTariff).filter(CustomsTariff.hs_code == hs_code).first()
    if tariff is None:
        tariff = CustomsTariff(
            hs_code=hs_code,
            hs_description="Loudspeakers",
        )
        db.add(tariff)
        db.flush()
    db.add(
        POLineItem(
            po_id=po.po_id,
            item_code="AUD-01",
            description_ar="معدات صوتية",
            description_en="Studio Monitor Speaker",
            quantity=40.0,
            unit_price=round(float(imp.estimated_cost) / 40.0, 2),
            total_price=imp.estimated_cost,
            unit_of_measure="PCS",
            gross_weight_kg=5000.0,
            net_weight_kg=4500.0,
            country_of_origin="EU",
            tariff_id=tariff.tariff_id,
        )
    )
    db.commit()

    # 1. Commercial Invoice matching system data (.xlsx CargoX format) + SWIFT payment
    inv_xlsx = CargoXStandardInvoiceService.generate_excel_template(db, import_file_id)
    _, _, p1 = _add_doc_version(
        db,
        import_file_id=import_file_id,
        doc_code=f"DOC-INV-{import_file_id}",
        doc_name="Commercial Invoice",
        version_number=1,
        filename="commercial_invoice_v1.xlsx",
        content_bytes=inv_xlsx,
    )
    created_files.append(p1)

    # 2. Bill of Lading matching system data
    bl_txt = "\n".join([
        "BILL OF LADING DRAFT",
        f"ACID: {ACID_W24}",
        "SHIPPER:",
        "Global Audio Manufacturing Co.",
        "CONSIGNEE:",
        "Delta Sound Electronics Ltd",
        "NOTIFY PARTY: Delta Sound Electronics Ltd",
        "IMPORTER TAX ID: 123456789",
        "BOOKING NO: BK-W24-001",
        "VESSEL AND VOYAGE NO: ALEXANDRIA STAR / V2401",
        "PORT OF LOADING: Shanghai Port",
        "PORT OF DISCHARGE: Alexandria, Egypt",
        "FREIGHT COLLECT",
        "INCOTERM: FOB",
        "40 PACKAGES",
        "GROSS WEIGHT: 5000 KG",
        "NET WEIGHT: 4500 KG",
    ])
    _, _, p2 = _add_doc_version(
        db,
        import_file_id=import_file_id,
        doc_code=f"DOC-BL-{import_file_id}",
        doc_name="Bill of Lading (B/L)",
        version_number=1,
        filename="bill_of_lading_v1.txt",
        content_text=bl_txt,
    )
    created_files.append(p2)

    # 3. Certificate of Origin (current attachment + certified W2.3 review session)
    _, _, p3 = _add_doc_version(
        db,
        import_file_id=import_file_id,
        doc_code=f"DOC-COO-{import_file_id}",
        doc_name="Certificate of Origin (EUR.1)",
        version_number=1,
        filename="eur1_v1.pdf",
        content_bytes=b"%PDF-1.4\n%W24 test EUR1 certificate\n",
    )
    created_files.append(p3)
    db.add(
        CertificateOfOriginReviewSession(
            coo_review_code=f"COO-W24-{import_file_id}",
            import_file_id=import_file_id,
            certificate_type="EUR.1",
            certificate_number="EUR1-W24-001",
            exporter_name="Global Audio Manufacturing Co.",
            importer_name="Delta Sound Electronics Ltd",
            country_of_origin="EU",
            destination_country="Egypt",
            has_discrepancies=False,
            has_critical_mismatch=False,
            status="Verified",
            is_active=True,
        )
    )

    # 4. Packing List
    _, _, p4 = _add_doc_version(
        db,
        import_file_id=import_file_id,
        doc_code=f"DOC-PKG-{import_file_id}",
        doc_name="Packing List",
        version_number=1,
        filename="packing_list_v1.txt",
        content_text="Packing List PL-W24-001 | 40 PACKAGES | Gross Weight 5000 KG",
    )
    created_files.append(p4)

    # Matching SWIFT transfer record (40000 EUR)
    db.add(
        PaymentRequestSession(
            payment_code=f"PAY-W24-{import_file_id}",
            title=f"Supplier SWIFT Transfer {import_file_id}",
            import_file_id=import_file_id,
            supplier_id=1,
            supplier_name="Global Audio Manufacturing Co.",
            currency_code="EUR",
            exchange_rate=55.0,
            requested_amount=40000.0,
            requested_amount_egp=2200000.0,
            due_date=date.today(),
            swift_transferred_amount=40000.0,
            swift_transferred_currency="EUR",
            swift_reference_no="SWFTW24001",
            status="Paid",
            is_active=True,
        )
    )
    db.commit()
    return created_files


# ── 1 & 2. Deferred Insurance Lifecycle & Arrival Alert ─────────────────────────


def test_defer_then_activate_insurance_and_validated_transitions(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=10,
        file_code="IMP-2026-DEF1",
        estimated_cost=20000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=2000.0,
    )
    op_headers = _auth_headers(db_session, "op_ins", "LOGISTICS_OPERATOR")
    expected_date = (date.today() + timedelta(days=10)).isoformat()

    # Defer insurance on shipment: CIF = (20000 + 2000) USD * 50 = 1,100,000 EGP
    # Premium = 220 USD (= 11,000 EGP) -> 1.0000% of CIF
    defer_resp = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 10,
            "expected_issuance_date": expected_date,
            "insurance_company_name": "Misr Insurance Co.",
            "premium_amount": 220.0,
            "currency": "USD",
            "deferral_reason": "Policy issued upon vessel discharge per corporate open cover.",
        },
    )
    assert defer_resp.status_code == 200, defer_resp.text
    cert = defer_resp.json()
    cert_id = cert["certificate_id"]
    assert cert["status"] == "DEFERRED"
    assert cert["is_deferred"] is True
    assert cert["expected_issuance_date"] == expected_date
    assert cert["insurance_company_name"] == "Misr Insurance Co."
    assert cert["total_payable_premium"] == 220.0
    assert cert["cif_value_egp"] == 1100000.0
    assert cert["cif_premium_rate_pct"] == 1.0

    # Validated transitions: cannot defer again while DEFERRED -> 409 Conflict
    second_defer = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 10,
            "expected_issuance_date": expected_date,
            "insurance_company_name": "Misr Insurance Co.",
            "premium_amount": 220.0,
            "currency": "USD",
        },
    )
    assert second_defer.status_code == 409

    # Activate deferred certificate -> ISSUED
    act_resp = client.post(
        f"/api/v1/cargo-insurance/certificates/{cert_id}/activate",
        headers=op_headers,
        json={"policy_number": "POL-MISR-2026-010"},
    )
    assert act_resp.status_code == 200, act_resp.text
    act = act_resp.json()
    assert act["status"] == "ISSUED"
    assert act["is_deferred"] is False
    assert act["policy_number"] == "POL-MISR-2026-010"
    assert act["activated_at"] is not None
    assert act["issued_at"] is not None

    # Validated transitions: cannot activate an already ISSUED certificate -> 409
    re_act = client.post(
        f"/api/v1/cargo-insurance/certificates/{cert_id}/activate",
        headers=op_headers,
        json={},
    )
    assert re_act.status_code == 409


def test_activate_deferred_insurance_after_arrival_and_arrival_alert(client, db_session):
    imp = _seed_shipment_file(
        db_session,
        import_file_id=11,
        file_code="IMP-2026-ARR1",
        estimated_cost=30000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1500.0,
    )
    vessel = Vessel(
        vessel_id=11,
        vessel_name="MSC ALEXANDRIA",
        imo_number="9911011",
        shipping_line_name="MSC",
        is_active=True,
    )
    db_session.add(vessel)
    tracking = ShipmentVesselTracking(
        tracking_code="TRK-W24-011",
        import_file_id=11,
        vessel_id=11,
        voyage_number="V2411",
        pol_port_code="CNSHA",
        pol_port_name="Shanghai",
        pod_port_name="Alexandria",
        pod_port_code="EGALY",
        estimated_arrival=datetime.now(timezone.utc) + timedelta(days=2),
        is_active=True,
    )
    db_session.add(tracking)
    db_session.commit()

    op_headers = _auth_headers(db_session, "op_arrival", "LOGISTICS_OPERATOR")
    defer_resp = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 11,
            "expected_issuance_date": (date.today() + timedelta(days=3)).isoformat(),
            "insurance_company_name": "Delta Insurance",
            "premium_amount": 315.0,
            "currency": "USD",
        },
    )
    assert defer_resp.status_code == 200
    cert_id = defer_resp.json()["certificate_id"]
    assert defer_resp.json()["arrival_alert_sent_at"] is None

    # Simulate vessel port arrival -> triggers deferred insurance alert
    VesselTrackingService(db_session).confirm_vessel_port_arrival(
        import_file_id=imp.import_file_id,
        actual_arrival_date=datetime.now(timezone.utc),
        user="tracker_bot",
    )

    notifs = (
        db_session.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "CargoInsuranceCertificate",
            SystemNotification.entity_id == cert_id,
            SystemNotification.category == "INSURANCE",
        )
        .all()
    )
    assert len(notifs) == 1
    assert not ARABIC_RE.search(notifs[0].title)
    assert not ARABIC_RE.search(notifs[0].message)
    assert "Deferred Insurance Due on Arrival" in notifs[0].title

    # Confirm arrival alert is not duplicated on repeated arrival sync
    VesselTrackingService(db_session).confirm_vessel_port_arrival(
        import_file_id=imp.import_file_id,
        actual_arrival_date=datetime.now(timezone.utc),
        user="tracker_bot",
    )
    assert (
        db_session.query(SystemNotification)
        .filter(
            SystemNotification.entity_type == "CargoInsuranceCertificate",
            SystemNotification.entity_id == cert_id,
            SystemNotification.category == "INSURANCE",
        )
        .count()
        == 1
    )

    # Activate after arrival with updated final EGP premium
    act_resp = client.post(
        f"/api/v1/cargo-insurance/certificates/{cert_id}/activate",
        headers=op_headers,
        json={
            "policy_number": "POL-DELTA-ARR-11",
            "premium_amount": 350.0,
            "currency": "USD",
        },
    )
    assert act_resp.status_code == 200, act_resp.text
    act = act_resp.json()
    assert act["status"] == "ISSUED"
    assert act["is_deferred"] is False
    assert act["arrival_alert_sent_at"] is not None
    assert act["total_payable_premium"] == 350.0


# ── 3 & 4. Multi-Currency CIF & Missing Premium ────────────────────────────────


def test_cif_calculation_multi_currency_independent_decimal(client, db_session):
    # Invoice = 40,000 EUR (@ 55.0 = 2,200,000 EGP)
    # Freight = 2,000 USD (@ 50.0 = 100,000 EGP)
    # Total CIF EGP = 2,300,000.00 EGP
    # Target Currency GBP (@ 64.0) -> 2,300,000 / 64 = 35,937.50 GBP
    # Deferred Premium = 5,750.00 EGP -> 5,750 / 2,300,000 * 100 = 0.2500%
    _seed_shipment_file(
        db_session,
        import_file_id=12,
        file_code="IMP-2026-MCFX",
        estimated_cost=40000.0,
        estimated_cost_currency="EUR",
        freight_cost_usd=2000.0,
    )
    op_headers = _auth_headers(db_session, "op_mcfx", "LOGISTICS_OPERATOR")

    cif_resp = client.get(
        "/api/v1/cargo-insurance/shipment-cif/12?target_currency=GBP",
        headers=op_headers,
    )
    assert cif_resp.status_code == 200, cif_resp.text
    cif_data = cif_resp.json()
    expected_inv_egp = (Decimal("40000") * Decimal("55")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    expected_frt_egp = (Decimal("2000") * Decimal("50")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    expected_cif_egp = expected_inv_egp + expected_frt_egp
    expected_cif_gbp = (expected_cif_egp / Decimal("64")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    assert cif_data["invoice_currency"] == "EUR"
    assert cif_data["freight_currency"] == "USD"
    assert cif_data["invoice_value_egp"] == float(expected_inv_egp)
    assert cif_data["freight_value_egp"] == float(expected_frt_egp)
    assert cif_data["cif_value_egp"] == float(expected_cif_egp)
    assert cif_data["cif_value_target"] == float(expected_cif_gbp)

    defer_resp = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 12,
            "expected_issuance_date": (date.today() + timedelta(days=5)).isoformat(),
            "insurance_company_name": "Allianz Egypt",
            "premium_egp": 5750.0,
            "currency": "GBP",
        },
    )
    assert defer_resp.status_code == 200, defer_resp.text
    deferred = defer_resp.json()
    expected_pct = ((Decimal("5750.00") / expected_cif_egp) * Decimal("100")).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    assert deferred["cif_value_egp"] == float(expected_cif_egp)
    assert deferred["total_premium_egp"] == 5750.0
    assert deferred["cif_premium_rate_pct"] == float(expected_pct)


def test_missing_or_zero_premium_and_missing_insurer_rejected(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=13,
        file_code="IMP-2026-NOPREM",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1000.0,
    )
    op_headers = _auth_headers(db_session, "op_noprem", "LOGISTICS_OPERATOR")
    exp_date = (date.today() + timedelta(days=5)).isoformat()

    # Missing premium completely -> 422
    r_missing = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 13,
            "expected_issuance_date": exp_date,
            "insurance_company_name": "Misr Insurance",
            "currency": "USD",
        },
    )
    assert r_missing.status_code == 422

    # Zero premium -> 422
    r_zero = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 13,
            "expected_issuance_date": exp_date,
            "insurance_company_name": "Misr Insurance",
            "premium_amount": 0.0,
            "currency": "USD",
        },
    )
    assert r_zero.status_code == 422

    # Missing insurer -> 422
    r_no_insurer = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 13,
            "expected_issuance_date": exp_date,
            "premium_amount": 150.0,
            "currency": "USD",
        },
    )
    assert r_no_insurer.status_code == 422

    # Activating a DEFERRED cert with zeroed premium -> 422
    ok = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 13,
            "expected_issuance_date": exp_date,
            "insurance_company_name": "Misr Insurance",
            "premium_amount": 150.0,
            "currency": "USD",
        },
    )
    assert ok.status_code == 200
    cid = ok.json()["certificate_id"]
    act_zero = client.post(
        f"/api/v1/cargo-insurance/certificates/{cid}/activate",
        headers=op_headers,
        json={"premium_amount": 0.0, "premium_egp": 0.0},
    )
    assert act_zero.status_code == 422


# ── 5, 6, 7, 8. Bank Package Checklist, Versioning, Form 4 Gate, AuditLog & 403 ──


def test_bank_package_incomplete_vs_complete_and_w11_swift_reuse(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=20,
        file_code="IMP-2026-PKG1",
        estimated_cost=40000.0,
        estimated_cost_currency="EUR",
        freight_cost_usd=2000.0,
    )
    op_headers = _auth_headers(db_session, "op_pkg", "LOGISTICS_OPERATOR")
    gm_headers = _auth_headers(db_session, "gm_pkg", "GENERAL_MANAGER")

    form4 = client.post(
        "/api/v1/bank-form4",
        headers=op_headers,
        json={
            "import_file_id": 20,
            "bank_name": "CIB Egypt",
            "financing_mode": "CAD",
            "currency": "EUR",
            "fx_amount": 40000.0,
            "nafeza_transmission_status": "AWAITING_BANK",
        },
    )
    assert form4.status_code == 201, form4.text
    form4_id = form4.json()["form4_id"]

    # 1. Incomplete package (zero documents) -> checklist INCOMPLETE & strict /advance blocked
    chk0 = client.get("/api/v1/bank-form4/bank-package/20", headers=op_headers)
    assert chk0.status_code == 200
    assert chk0.json()["is_complete"] is False
    assert chk0.json()["status"] == "INCOMPLETE"
    assert set(chk0.json()["missing_items"]) == {
        "COMMERCIAL_INVOICE",
        "BILL_OF_LADING",
        "CERTIFICATE_OF_ORIGIN",
        "PACKING_LIST",
    }

    blocked0 = client.post(
        f"/api/v1/bank-form4/{form4_id}/advance",
        headers=gm_headers,
        json={"version": form4.json()["version"], "target_status": "TRANSMITTED"},
    )
    assert blocked0.status_code == 400
    assert blocked0.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # 2. Seed all 4 current matching docs + SWIFT -> package becomes COMPLETE -> Form 4 advances
    cleanup_paths = _seed_complete_bank_package(db_session, import_file_id=20)
    try:
        chk1 = client.get("/api/v1/bank-form4/bank-package/20", headers=op_headers)
        assert chk1.status_code == 200
        assert chk1.json()["items"] == [] or chk1.json()["blocking_reasons"] == []
        assert chk1.json()["is_complete"] is True
        assert chk1.json()["status"] == "COMPLETE"
        assert chk1.json()["can_advance_form4"] is True
        assert chk1.json()["swift_compliant"] is True

        # Now add W1.1 violation (payment request transferred LESS than invoice without W1.1 exception)
        pay = db_session.query(PaymentRequestSession).filter(PaymentRequestSession.import_file_id == 20).first()
        pay.swift_transferred_amount = 35000.0
        db_session.commit()

        chk_swift_fail = client.get("/api/v1/bank-form4/bank-package/20", headers=op_headers)
        assert chk_swift_fail.status_code == 200
        assert chk_swift_fail.json()["is_complete"] is False
        assert chk_swift_fail.json()["swift_compliant"] is False
        assert "SWIFT_COMPLIANCE" in chk_swift_fail.json()["failed_items"]

        # Restore SWIFT match -> Form 4 advances cleanly
        pay.swift_transferred_amount = 40000.0
        db_session.commit()

        adv = client.post(
            f"/api/v1/bank-form4/{form4_id}/advance",
            headers=op_headers,
            json={"version": form4.json()["version"], "target_status": "TRANSMITTED", "form4_number": "F4-W24-COMPLETE-20"},
        )
        assert adv.status_code == 200, adv.text
        assert adv.json()["nafeza_transmission_status"] == "TRANSMITTED"
    finally:
        for p in cleanup_paths:
            if p.exists():
                p.unlink()


def test_bank_package_document_version_change_updates_checklist(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=21,
        file_code="IMP-2026-VER",
        estimated_cost=40000.0,
        estimated_cost_currency="EUR",
        freight_cost_usd=2000.0,
    )
    op_headers = _auth_headers(db_session, "op_ver", "LOGISTICS_OPERATOR")
    form4 = client.post(
        "/api/v1/bank-form4",
        headers=op_headers,
        json={
            "import_file_id": 21,
            "bank_name": "NBE",
            "financing_mode": "CAD",
            "currency": "EUR",
            "fx_amount": 40000.0,
        },
    )
    assert form4.status_code == 201
    form4_id = form4.json()["form4_id"]

    cleanup_paths = _seed_complete_bank_package(db_session, import_file_id=21)
    try:
        chk1 = client.get("/api/v1/bank-form4/bank-package/21", headers=op_headers)
        assert chk1.json()["is_complete"] is True
        bl_item_v1 = next(it for it in chk1.json()["items"] if it["item_code"] == "BILL_OF_LADING")
        assert bl_item_v1["current_version_number"] == 1

        # Upload B/L v2 (is_current=True) with a material ACID / Shipper mismatch
        bad_bl_txt = "\n".join([
            "ACID: 9999999999999999999",
            "Shipper: WRONG SUPPLIER CO.",
            "Consignee: Delta Sound Electronics Ltd",
            "Booking No: WRONG-BK",
            "Vessel Name: MSC ALEXANDRIA",
            "POL: Shanghai Port",
            "POD: Alexandria Port",
        ])
        _, _, p_v2 = _add_doc_version(
            db_session,
            import_file_id=21,
            doc_code="DOC-BL-21",
            doc_name="Bill of Lading (B/L)",
            version_number=2,
            filename="bill_of_lading_v2.txt",
            content_text=bad_bl_txt,
            is_current=True,
        )
        cleanup_paths.append(p_v2)

        chk2 = client.get("/api/v1/bank-form4/bank-package/21", headers=op_headers)
        assert chk2.status_code == 200
        assert chk2.json()["is_complete"] is False
        assert "BILL_OF_LADING" in chk2.json()["failed_items"]
        bl_item_v2 = next(it for it in chk2.json()["items"] if it["item_code"] == "BILL_OF_LADING")
        assert bl_item_v2["current_version_number"] == 2

        # Form 4 advance must now be blocked even on /nafeza-transmission
        blk = client.post(
            f"/api/v1/bank-form4/{form4_id}/nafeza-transmission",
            headers=op_headers,
            json={"version": 1, "nafeza_transmission_status": "TRANSMITTED"},
        )
        assert blk.status_code == 400

        # Upload B/L v3 fixing the discrepancy -> checklist flips back to COMPLETE on v3
        good_bl_txt = "\n".join([
            "BILL OF LADING DRAFT",
            f"ACID: {ACID_W24}",
            "SHIPPER:",
            "Global Audio Manufacturing Co.",
            "CONSIGNEE:",
            "Delta Sound Electronics Ltd",
            "NOTIFY PARTY: Delta Sound Electronics Ltd",
            "IMPORTER TAX ID: 123456789",
            "BOOKING NO: BK-W24-001",
            "VESSEL AND VOYAGE NO: ALEXANDRIA STAR / V2401",
            "PORT OF LOADING: Shanghai Port",
            "PORT OF DISCHARGE: Alexandria, Egypt",
            "FREIGHT COLLECT",
            "INCOTERM: FOB",
            "40 PACKAGES",
            "GROSS WEIGHT: 5000 KG",
            "NET WEIGHT: 4500 KG",
        ])
        _, _, p_v3 = _add_doc_version(
            db_session,
            import_file_id=21,
            doc_code="DOC-BL-21",
            doc_name="Bill of Lading (B/L)",
            version_number=3,
            filename="bill_of_lading_v3.txt",
            content_text=good_bl_txt,
            is_current=True,
        )
        cleanup_paths.append(p_v3)

        chk3 = client.get("/api/v1/bank-form4/bank-package/21", headers=op_headers)
        assert chk3.json()["is_complete"] is True
        bl_item_v3 = next(it for it in chk3.json()["items"] if it["item_code"] == "BILL_OF_LADING")
        assert bl_item_v3["current_version_number"] == 3

        ok = client.post(
            f"/api/v1/bank-form4/{form4_id}/advance",
            headers=op_headers,
            json={"version": 1, "target_status": "ACCEPTED", "form4_number": "F4-W24-V3-OK"},
        )
        assert ok.status_code == 200
        assert ok.json()["nafeza_transmission_status"] == "ACCEPTED"
    finally:
        for p in cleanup_paths:
            if p.exists():
                p.unlink()


def test_bank_package_manager_exception_audit_log_and_403_roles(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=22,
        file_code="IMP-2026-EXC",
        estimated_cost=25000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1000.0,
    )
    gm_headers = _auth_headers(db_session, "gm_exc", "GENERAL_MANAGER")
    op_headers = _auth_headers(db_session, "op_exc", "LOGISTICS_OPERATOR")
    customs_headers = _auth_headers(db_session, "cus_exc", "CUSTOMS_OFFICER")
    finance_headers = _auth_headers(db_session, "fin_exc", "FINANCE_OFFICER")
    auditor_headers = _auth_headers(db_session, "aud_exc", "AUDITOR_VIEWER")

    # Seed partial package (missing COO & Packing List)
    _, _, p_inv = _add_doc_version(
        db_session,
        import_file_id=22,
        doc_code="DOC-INV-22",
        doc_name="Commercial Invoice",
        version_number=1,
        filename="inv_partial.txt",
        content_text=f"ACID: {ACID_W24}\nTotal Amount: 25000\nCurrency: USD",
    )
    try:
        form4 = client.post(
            "/api/v1/bank-form4",
            headers=op_headers,
            json={
                "import_file_id": 22,
                "bank_name": "Banque Misr",
                "financing_mode": "CAD",
                "currency": "USD",
                "fx_amount": 25000.0,
            },
        )
        assert form4.status_code == 201
        form4_id = form4.json()["form4_id"]

        # Non-manager roles must receive 403 Forbidden when trying override or inline override
        for denied_hdrs in (op_headers, customs_headers, finance_headers, auditor_headers):
            r_ovr = client.post(
                "/api/v1/bank-form4/bank-package/22/override",
                headers=denied_hdrs,
                json={"reason": "Attempted unauthorized package override"},
            )
            assert r_ovr.status_code == 403

        # Operator has bank_form4.manage so /advance is reachable, but inline override_exception=True must 403!
        r_inline_op = client.post(
            f"/api/v1/bank-form4/{form4_id}/advance",
            headers=op_headers,
            json={
                "version": form4.json()["version"],
                "target_status": "TRANSMITTED",
                "override_exception": True,
                "exception_reason": "Operator trying to self-override incomplete package",
            },
        )
        assert r_inline_op.status_code == 403

        # Insurance deferral/activation must also return 403 for read-only / customs roles and 401 without token
        r_unauth = client.post(
            "/api/v1/cargo-insurance/defer",
            json={
                "import_file_id": 22,
                "expected_issuance_date": date.today().isoformat(),
                "insurance_company_name": "Misr Insurance",
                "premium_amount": 100.0,
                "currency": "USD",
            },
        )
        assert r_unauth.status_code == 401
        r_customs_ins = client.post(
            "/api/v1/cargo-insurance/defer",
            headers=customs_headers,
            json={
                "import_file_id": 22,
                "expected_issuance_date": date.today().isoformat(),
                "insurance_company_name": "Misr Insurance",
                "premium_amount": 100.0,
                "currency": "USD",
            },
        )
        assert r_customs_ins.status_code == 403

        # Short override reason (< 5 chars) rejected with 400 even for General Manager
        r_short = client.post(
            "/api/v1/bank-form4/bank-package/22/override",
            headers=gm_headers,
            json={"reason": "ok"},
        )
        assert r_short.status_code == 400

        # Authorized General Manager records exception -> logged in AuditLog -> Form 4 advances
        reason_text = "Approved bank package submission while courier delivers stamped originals."
        r_gm_ovr = client.post(
            "/api/v1/bank-form4/bank-package/22/override",
            headers=gm_headers,
            json={"reason": reason_text, "notes": "GM sign-off"},
        )
        assert r_gm_ovr.status_code == 200, r_gm_ovr.text
        assert r_gm_ovr.json()["status"] == "OVERRIDDEN"
        assert r_gm_ovr.json()["can_advance_form4"] is True

        audit_row = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.entity_type == "BankPackageChecklist",
                AuditLog.entity_id == 22,
                AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
            )
            .order_by(AuditLog.log_id.desc())
            .first()
        )
        assert audit_row is not None
        assert audit_row.performed_by == "gm_exc"
        meta = json.loads(audit_row.new_values)
        assert meta["reason"] == reason_text
        assert meta["approved_by_role"] == "GENERAL_MANAGER"
        assert not ARABIC_RE.search(audit_row.changes_summary or "")

        r_adv = client.post(
            f"/api/v1/bank-form4/{form4_id}/advance",
            headers=op_headers,
            json={"version": form4.json()["version"], "target_status": "TRANSMITTED", "form4_number": "F4-OVR-22"},
        )
        assert r_adv.status_code == 200, r_adv.text
        assert r_adv.json()["nafeza_transmission_status"] == "TRANSMITTED"
    finally:
        if p_inv.exists():
            p_inv.unlink()


def test_r1_r2_all_form4_advancing_paths_block_empty_package_and_respect_legacy_received(client, db_session):
    from modules.bank_form4.model import BankForm4Record
    from modules.import_documentation.model import BankingDocumentSession
    from modules.import_files.schemas import ImportFileUpdate
    from modules.import_files.import_file_lifecycle_service import update_import_file_service

    _seed_shipment_file(
        db_session,
        import_file_id=30,
        file_code="IMP-2026-R1R2",
        estimated_cost=20000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1000.0,
    )
    _seed_shipment_file(
        db_session,
        import_file_id=31,
        file_code="IMP-2026-LEGACY",
        estimated_cost=20000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1000.0,
    )
    gm_headers = _auth_headers(db_session, "gm_r1r2", "GENERAL_MANAGER")
    op_headers = _auth_headers(db_session, "op_r1r2", "LOGISTICS_OPERATOR")

    # 1. Empty package (0 docs): POST /bank-form4 with ACCEPTED must return 400 BANK_PACKAGE_INCOMPLETE
    r_create_acc = client.post(
        "/api/v1/bank-form4",
        headers=op_headers,
        json={
            "import_file_id": 30,
            "bank_name": "CIB Egypt",
            "financing_mode": "CAD",
            "currency": "USD",
            "fx_amount": 20000.0,
            "nafeza_transmission_status": "ACCEPTED",
        },
    )
    assert r_create_acc.status_code == 400
    assert r_create_acc.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Draft AWAITING_BANK creation succeeds, then advancing on ALL paths must block with 400
    r_draft = client.post(
        "/api/v1/bank-form4",
        headers=op_headers,
        json={
            "import_file_id": 30,
            "bank_name": "CIB Egypt",
            "financing_mode": "CAD",
            "currency": "USD",
            "fx_amount": 20000.0,
            "nafeza_transmission_status": "AWAITING_BANK",
        },
    )
    assert r_draft.status_code == 201
    form4_id = r_draft.json()["form4_id"]

    # Path 2: PUT /bank-form4/{id} with TRANSMITTED
    r_put_f4 = client.put(
        f"/api/v1/bank-form4/{form4_id}",
        headers=op_headers,
        json={"version": r_draft.json()["version"], "nafeza_transmission_status": "TRANSMITTED"},
    )
    assert r_put_f4.status_code == 400
    assert r_put_f4.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Path 3: POST /bank-form4/{id}/nafeza-transmission with ACCEPTED
    r_naf = client.post(
        f"/api/v1/bank-form4/{form4_id}/nafeza-transmission",
        headers=op_headers,
        json={"version": r_draft.json()["version"], "nafeza_transmission_status": "ACCEPTED"},
    )
    assert r_naf.status_code == 400
    assert r_naf.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Path 4: POST /bank-form4/{id}/advance
    r_adv = client.post(
        f"/api/v1/bank-form4/{form4_id}/advance",
        headers=op_headers,
        json={"version": r_draft.json()["version"], "target_status": "TRANSMITTED"},
    )
    assert r_adv.status_code == 400
    assert r_adv.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Path 5: POST /import-documentation/banking-documents directly with non-PENDING reference / received_date (R1!)
    r_bdoc_direct = client.post(
        "/api/v1/import-documentation/banking-documents",
        headers=op_headers,
        json={
            "doc_type": "Form 4",
            "import_file_id": 30,
            "bank_name": "CIB Egypt",
            "doc_reference_number": "F4-BYPASS-30",
            "amount": 20000.0,
            "currency_code": "USD",
            "received_date": date.today().isoformat(),
        },
    )
    assert r_bdoc_direct.status_code == 400
    assert r_bdoc_direct.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Creating in Requested state (PENDING) succeeds, then PUT status="Form Issued" and POST /receive both block
    r_bdoc_req = client.post(
        "/api/v1/import-documentation/banking-documents",
        headers=op_headers,
        json={
            "doc_type": "Form 4",
            "import_file_id": 30,
            "bank_name": "CIB Egypt",
            "doc_reference_number": "PENDING",
            "amount": 20000.0,
            "currency_code": "USD",
            "request_date": date.today().isoformat(),
        },
    )
    assert r_bdoc_req.status_code == 201
    bank_doc_id = r_bdoc_req.json()["bank_doc_id"]

    # Path 6: PUT /import-documentation/banking-documents/{id}
    r_bdoc_put = client.put(
        f"/api/v1/import-documentation/banking-documents/{bank_doc_id}",
        headers=op_headers,
        json={"version": r_bdoc_req.json()["version"], "status": "Form Issued", "doc_reference_number": "F4-PUT-30"},
    )
    assert r_bdoc_put.status_code == 400
    assert r_bdoc_put.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Path 7: POST /import-documentation/banking-documents/{id}/receive
    r_bdoc_rcv = client.post(
        f"/api/v1/import-documentation/banking-documents/{bank_doc_id}/receive",
        headers=op_headers,
        json={"version": r_bdoc_req.json()["version"], "form4_number": "F4-RCV-30", "received_date": date.today().isoformat()},
    )
    assert r_bdoc_rcv.status_code == 400
    assert r_bdoc_rcv.json()["detail"]["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Path 8: Direct ImportFile update setting form4_no on file without prior Form 4 must also block
    with pytest.raises(Exception) as exc_imp:
        update_import_file_service(
            db_session,
            30,
            ImportFileUpdate(form4_no="F4-DIRECT-FILE-30", version=1),
            actor="op_r1r2",
        )
    assert exc_imp.value.status_code == 400
    assert exc_imp.value.detail["error_code"] == "BANK_PACKAGE_INCOMPLETE"

    # Manager override allows advancing cleanly on POST /receive and POST /advance
    r_ovr = client.post(
        "/api/v1/bank-form4/bank-package/30/override",
        headers=gm_headers,
        json={"reason": "Approved Form 4 advancement on empty package exception"},
    )
    assert r_ovr.status_code == 200
    assert r_ovr.json()["can_advance_form4"] is True

    r_bdoc_rcv_ok = client.post(
        f"/api/v1/import-documentation/banking-documents/{bank_doc_id}/receive",
        headers=op_headers,
        json={"version": r_bdoc_req.json()["version"], "form4_number": "F4-RCV-30-OK", "received_date": date.today().isoformat()},
    )
    assert r_bdoc_rcv_ok.status_code == 200
    assert r_bdoc_rcv_ok.json()["status"] == "Received"

    # Legacy file already ACCEPTED / Received before update must NOT be reopened
    legacy_f4 = BankForm4Record(
        import_file_id=31,
        import_file_code="IMP-2026-LEGACY",
        bank_name="NBE",
        financing_mode="CAD",
        currency="USD",
        fx_amount=20000.0,
        form4_number="F4-LEGACY-ACC-31",
        nafeza_transmission_status="ACCEPTED",
        is_active=True,
    )
    legacy_bdoc = BankingDocumentSession(
        bank_doc_code="FORM4-2026-LEG31",
        doc_type="Form 4",
        import_file_id=31,
        bank_name="NBE",
        doc_reference_number="F4-LEGACY-ACC-31",
        amount=20000.0,
        currency_code="USD",
        request_date=date.today() - timedelta(days=3),
        received_date=date.today() - timedelta(days=1),
        status="Received",
        is_active=True,
    )
    db_session.add_all([legacy_f4, legacy_bdoc])
    db_session.commit()
    db_session.refresh(legacy_f4)
    db_session.refresh(legacy_bdoc)

    r_leg_put = client.put(
        f"/api/v1/bank-form4/{legacy_f4.form4_id}",
        headers=op_headers,
        json={"version": legacy_f4.version, "nafeza_transmission_status": "ACCEPTED", "notes": "Legacy note update"},
    )
    assert r_leg_put.status_code == 200

    r_leg_bdoc = client.put(
        f"/api/v1/import-documentation/banking-documents/{legacy_bdoc.bank_doc_id}",
        headers=op_headers,
        json={"version": legacy_bdoc.version, "status": "Received", "notes": "Legacy correction note"},
    )
    assert r_leg_bdoc.status_code == 200


def test_r3_r4_currency_change_fx_validation_and_explicit_invoice_currency(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=32,
        file_code="IMP-2026-R3R4",
        estimated_cost=40000.0,
        estimated_cost_currency="EUR",
        freight_cost_usd=2000.0,
    )
    op_headers = _auth_headers(db_session, "op_r3r4", "LOGISTICS_OPERATOR")

    # R4: Defer in USD while shipment invoice is EUR -> cert.invoice_currency == "EUR"
    defer_resp = client.post(
        "/api/v1/cargo-insurance/defer",
        headers=op_headers,
        json={
            "import_file_id": 32,
            "expected_issuance_date": (date.today() + timedelta(days=5)).isoformat(),
            "insurance_company_name": "Misr Insurance",
            "premium_amount": 115.0,
            "currency": "USD",
        },
    )
    assert defer_resp.status_code == 200, defer_resp.text
    cert = defer_resp.json()
    cert_id = cert["certificate_id"]
    assert cert["currency"] == "USD"
    assert cert["invoice_currency"] == "EUR"
    assert cert["freight_currency"] == "USD"
    assert cert["exchange_rate"] == pytest.approx(50.0)

    # R3: Changing currency on activation to CHF (no DB FX rate and no explicit exchange_rate) must fail 409!
    bad_act = client.post(
        f"/api/v1/cargo-insurance/certificates/{cert_id}/activate",
        headers=op_headers,
        json={"currency": "CHF", "premium_amount": 100.0},
    )
    assert bad_act.status_code == 409

    # Still DEFERRED, not mutated
    cert_check = db_session.query(CargoInsuranceCertificate).filter_by(certificate_id=cert_id).one()
    assert cert_check.status == "DEFERRED"
    assert cert_check.currency == "USD"

    # Activating with EUR (which has DB rate 55.0) must resolve 55.0 (NOT inherit 50.0 from USD!)
    ok_act = client.post(
        f"/api/v1/cargo-insurance/certificates/{cert_id}/activate",
        headers=op_headers,
        json={"currency": "EUR", "premium_amount": 104.55},
    )
    assert ok_act.status_code == 200, ok_act.text
    act_data = ok_act.json()
    assert act_data["status"] == "ISSUED"
    assert act_data["currency"] == "EUR"
    assert act_data["invoice_currency"] == "EUR"
    assert act_data["exchange_rate"] == pytest.approx(55.0)
    # CIF EGP = 2,300,000.00 -> in EUR (@ 55.0) = 41,818.18 EUR
    assert act_data["cif_value"] == pytest.approx(41818.18)


def test_r5_unreadable_or_missing_bl_and_coo_files_reported_without_crash(client, db_session, monkeypatch):
    _seed_shipment_file(
        db_session,
        import_file_id=33,
        file_code="IMP-2026-R5",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=500.0,
    )
    op_headers = _auth_headers(db_session, "op_r5", "LOGISTICS_OPERATOR")

    # 1. Missing physical files on disk for B/L and COO
    _, _, p_bl = _add_doc_version(
        db_session,
        import_file_id=33,
        doc_code="DOC-BL-33",
        doc_name="Bill of Lading (B/L)",
        version_number=1,
        filename="missing_bl.txt",
        content_text="temp",
    )
    _, _, p_coo = _add_doc_version(
        db_session,
        import_file_id=33,
        doc_code="DOC-COO-33",
        doc_name="Certificate of Origin (COO)",
        version_number=1,
        filename="missing_coo.pdf",
        content_bytes=b"%PDF-1.4",
    )
    p_bl.unlink()
    p_coo.unlink()

    r_missing = client.get("/api/v1/bank-form4/bank-package/33", headers=op_headers)
    assert r_missing.status_code == 200, r_missing.text
    d1 = r_missing.json()
    assert d1["is_complete"] is False
    assert d1["can_advance_form4"] is False
    assert "BILL_OF_LADING" in d1["missing_items"]
    assert "CERTIFICATE_OF_ORIGIN" in d1["missing_items"]

    # 2. Corrupt/unparseable content causing compare_document_package_service to raise HTTPException
    _, _, p_bl2 = _add_doc_version(
        db_session,
        import_file_id=33,
        doc_code="DOC-BL-33",
        doc_name="Bill of Lading (B/L)",
        version_number=2,
        filename="corrupt_bl.txt",
        content_text="CORRUPT UNREADABLE BL DATA",
    )
    _, _, p_coo2 = _add_doc_version(
        db_session,
        import_file_id=33,
        doc_code="DOC-COO-33",
        doc_name="Certificate of Origin (COO)",
        version_number=2,
        filename="corrupt_coo.txt",
        content_text="CORRUPT UNREADABLE COO DATA",
    )
    from fastapi import HTTPException as _HTTPExc

    def _boom(*args, **kwargs):
        raise _HTTPExc(status_code=400, detail="Unreadable document structure")

    monkeypatch.setattr("modules.bank_form4.bank_package_service.compare_document_package_service", _boom)
    try:
        r_corrupt = client.get("/api/v1/bank-form4/bank-package/33", headers=op_headers)
        assert r_corrupt.status_code == 200, r_corrupt.text
        d2 = r_corrupt.json()
        assert d2["is_complete"] is False
        assert d2["can_advance_form4"] is False
        assert "BILL_OF_LADING" in d2["failed_items"]
        assert "CERTIFICATE_OF_ORIGIN" in d2["failed_items"]
    finally:
        for p in (p_bl2, p_coo2):
            if p.exists():
                p.unlink()


def test_r7_no_audit_log_recorded_when_operation_fails_after_override(client, db_session):
    _seed_shipment_file(
        db_session,
        import_file_id=34,
        file_code="IMP-2026-R7A",
        estimated_cost=15000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=500.0,
    )
    _seed_shipment_file(
        db_session,
        import_file_id=35,
        file_code="IMP-2026-R7B",
        estimated_cost=15000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=500.0,
    )
    gm_headers = _auth_headers(db_session, "gm_r7", "GENERAL_MANAGER")
    op_headers = _auth_headers(db_session, "op_r7", "LOGISTICS_OPERATOR")
    admin_headers = _auth_headers(db_session, "adm_r7", "ADMIN")

    # Seed existing Form 4 number to force 409 duplicate failure on file 34
    f4_existing = client.post(
        "/api/v1/bank-form4",
        headers=gm_headers,
        json={
            "import_file_id": 35,
            "bank_name": "NBE",
            "financing_mode": "CAD",
            "currency": "USD",
            "fx_amount": 15000.0,
            "form4_number": "F4-TAKEN-R7",
        },
    )
    assert f4_existing.status_code == 201

    f4_target = client.post(
        "/api/v1/bank-form4",
        headers=gm_headers,
        json={
            "import_file_id": 34,
            "bank_name": "NBE",
            "financing_mode": "CAD",
            "currency": "USD",
            "fx_amount": 15000.0,
        },
    )
    assert f4_target.status_code == 201
    f4_id = f4_target.json()["form4_id"]

    # 1. Fail via duplicate form4_number on nafeza-transmission with valid GM override -> 409 and ZERO AuditLog!
    r_fail_dup = client.post(
        f"/api/v1/bank-form4/{f4_id}/nafeza-transmission",
        headers=gm_headers,
        json={
            "nafeza_transmission_status": "ACCEPTED",
            "form4_number": "F4-TAKEN-R7",
            "override_exception": True,
            "exception_reason": "Valid manager override on failing duplicate call",
        },
    )
    assert r_fail_dup.status_code == 409

    # 2. Fail via received_date < request_date on banking-documents/{id}/receive with valid Admin override -> 400 and ZERO AuditLog!
    bdoc = client.post(
        "/api/v1/import-documentation/banking-documents",
        headers=op_headers,
        json={
            "doc_type": "Form 4",
            "import_file_id": 34,
            "bank_name": "NBE",
            "amount": 15000.0,
            "currency_code": "USD",
            "request_date": date.today().isoformat(),
        },
    )
    assert bdoc.status_code == 201
    bdoc_id = bdoc.json()["bank_doc_id"]

    r_fail_date = client.post(
        f"/api/v1/import-documentation/banking-documents/{bdoc_id}/receive",
        headers=admin_headers,
        json={
            "version": bdoc.json()["version"],
            "form4_number": "F4-BAD-DATE-34",
            "received_date": (date.today() - timedelta(days=5)).isoformat(),
            "override_exception": True,
            "exception_reason": "Valid manager override on failing date call",
        },
    )
    assert r_fail_date.status_code == 400

    audit_count = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "BankPackageChecklist",
            AuditLog.entity_id == 34,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .count()
    )
    assert audit_count == 0


# ── 9. Alembic Upgrade / Downgrade Round-Trip on Isolated Temp DB ───────────────


def test_alembic_w24_migration_upgrade_downgrade_round_trip(tmp_path):
    import sqlite3

    root = Path(__file__).resolve().parents[2]
    db_file = tmp_path / "w24_migration_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    w24_cols = {
        "invoice_currency",
        "is_deferred",
        "expected_issuance_date",
        "deferral_reason",
        "deferred_at",
        "deferred_by",
        "activated_at",
        "activated_by",
        "cif_premium_rate_pct",
        "arrival_alert_sent_at",
    }

    # Build a clean pre-W2.4 SQLite schema stamped at d8f3a1b2c4e5 with a legacy row
    engine = create_engine(db_url)
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    # Stamp at head then downgrade to d8f3a1b2c4e5 so pre-W2.4 schema is exact
    command.stamp(cfg, "e9b4c2d1f0a3")
    command.downgrade(cfg, "d8f3a1b2c4e5")

    conn_sq = sqlite3.connect(db_file)
    conn_sq.execute(
        """
        INSERT INTO cargo_insurance_certificates (
            certificate_code, policy_type, insured_entity_name, transport_mode,
            port_of_loading, port_of_discharge, currency, exchange_rate,
            invoice_value, freight_cost, other_logistics_costs, cif_value,
            markup_percentage, insured_value, coverage_clause, include_war_and_strikes,
            base_rate, war_rate, base_premium, war_strikes_premium, minimum_premium,
            net_premium, issuance_fee, tax_rate, tax_amount, total_payable_premium,
            cif_value_egp, insured_value_egp, net_premium_egp, stamp_duty_egp,
            specific_tax_egp, supervisory_fees_egp, issuance_fee_egp, total_premium_egp,
            is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp,
            status, created_at, created_by, updated_at, updated_by, is_active
        ) VALUES (
            'INS-LEGACY-001', 'SPECIFIC', 'Legacy Importer', 'OCEAN',
            'Shanghai', 'Alexandria', 'USD', 50.0,
            10000.0, 1000.0, 0.0, 11000.0,
            0.1, 12100.0, 'ICC_A', 1,
            0.0025, 0.0005, 30.25, 6.05, 30.0,
            36.3, 15.0, 0.05, 2.57, 53.87,
            550000.0, 605000.0, 1815.0, 99.83,
            3.0, 16.34, 50.0, 1984.17,
            0, 0.01, 0.0,
            'DRAFT', '2026-12-01 00:00:00', 'legacy', '2026-12-01 00:00:00', 'legacy', 1
        )
        """
    )
    conn_sq.commit()
    conn_sq.close()

    engine_pre = create_engine(db_url)
    with engine_pre.connect() as conn:
        cols_before = {c["name"] for c in sa.inspect(conn).get_columns("cargo_insurance_certificates")}
    engine_pre.dispose()
    assert w24_cols.isdisjoint(cols_before)

    # Upgrade to W2.4 head revision (e9b4c2d1f0a3)
    command.upgrade(cfg, "head")
    engine_up = create_engine(db_url)
    with engine_up.connect() as conn:
        cols_after_up = {c["name"] for c in sa.inspect(conn).get_columns("cargo_insurance_certificates")}
        legacy_row = conn.execute(
            sa.text("SELECT status, is_deferred, expected_issuance_date FROM cargo_insurance_certificates WHERE certificate_code = 'INS-LEGACY-001'")
        ).fetchone()
    engine_up.dispose()
    assert w24_cols.issubset(cols_after_up)
    assert legacy_row is not None
    assert legacy_row[0] == "DRAFT"
    assert int(legacy_row[1]) == 0
    assert legacy_row[2] is None

    # Downgrade back to d8f3a1b2c4e5 -> columns cleanly removed, legacy row preserved
    command.downgrade(cfg, "d8f3a1b2c4e5")
    engine_down = create_engine(db_url)
    with engine_down.connect() as conn:
        cols_after_down = {c["name"] for c in sa.inspect(conn).get_columns("cargo_insurance_certificates")}
        legacy_preserved = conn.execute(
            sa.text("SELECT certificate_code FROM cargo_insurance_certificates WHERE certificate_code = 'INS-LEGACY-001'")
        ).fetchone()
    engine_down.dispose()
    assert w24_cols.isdisjoint(cols_after_down)
    assert legacy_preserved is not None

    # Re-upgrade to e9b4c2d1f0a3 cleanly
    command.upgrade(cfg, "head")
    engine_final = create_engine(db_url)
    with engine_final.connect() as conn:
        cols_final = {c["name"] for c in sa.inspect(conn).get_columns("cargo_insurance_certificates")}
    engine_final.dispose()
    assert w24_cols.issubset(cols_final)


def test_legacy_accepted_form4_without_docs_advances_to_declaration_46(client, db_session):
    """
    Verify a legacy file with Form 4 ACCEPTED before the update (0 docs, no override)
    is not reopened and can proceed to the next lifecycle step (CS-03 Declaration 46 / STEP_13->STEP_14).
    """
    from modules.bank_form4.model import BankForm4Record
    from modules.import_documentation.model import BankingDocumentSession

    imp = _seed_shipment_file(
        db_session,
        import_file_id=36,
        file_code="IMP-2026-LEG36",
        estimated_cost=30000.0,
        estimated_cost_currency="USD",
        freight_cost_usd=1000.0,
    )
    imp.form4_no = "F4-LEG-ACCEPTED-36"
    imp.form4_received_date = date.today() - timedelta(days=2)
    imp.current_step_code = "STEP_13"

    legacy_f4 = BankForm4Record(
        import_file_id=36,
        import_file_code="IMP-2026-LEG36",
        bank_name="NBE",
        financing_mode="CAD",
        currency="USD",
        fx_amount=30000.0,
        form4_number="F4-LEG-ACCEPTED-36",
        nafeza_transmission_status="ACCEPTED",
        is_active=True,
    )
    legacy_bdoc = BankingDocumentSession(
        bank_doc_code="FORM4-2026-LEG36",
        doc_type="Form 4",
        import_file_id=36,
        bank_name="NBE",
        doc_reference_number="F4-LEG-ACCEPTED-36",
        amount=30000.0,
        currency_code="USD",
        request_date=date.today() - timedelta(days=4),
        received_date=date.today() - timedelta(days=2),
        status="Received",
        is_active=True,
    )
    db_session.add_all([legacy_f4, legacy_bdoc])
    db_session.commit()
    db_session.refresh(legacy_f4)

    # Confirm 0 documents and 0 manager exceptions on file 36
    assert (
        db_session.query(ShipmentDocumentItem)
        .filter(ShipmentDocumentItem.import_file_id == 36, ShipmentDocumentItem.is_active == True)
        .count()
        == 0
    )
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "BankPackageChecklist",
            AuditLog.entity_id == 36,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .count()
        == 0
    )

    op_headers = _auth_headers(db_session, "op_leg36", "LOGISTICS_OPERATOR")
    customs_headers = _auth_headers(db_session, "cus_leg36", "CUSTOMS_OFFICER")

    # Accepted Form 4 is not reopened on non-advancing / idempotent updates
    r_f4_put = client.put(
        f"/api/v1/bank-form4/{legacy_f4.form4_id}",
        headers=op_headers,
        json={"version": legacy_f4.version, "nafeza_transmission_status": "ACCEPTED", "notes": "Legacy note"},
    )
    assert r_f4_put.status_code == 200, r_f4_put.text

    # Next lifecycle step after Form 4 (STEP_12 -> STEP_13): register Customs Declaration 46 (CS-03)
    r_dec46 = client.post(
        "/api/v1/customs-clearance/register-declaration-46",
        headers=customs_headers,
        json={
            "import_file_id": 36,
            "declaration_46_no": "DEC46-LEG-36",
            "customs_office_name": "Alexandria Port Customs",
            "channel_type": "Yellow Channel",
        },
    )
    assert r_dec46.status_code == 200, r_dec46.text
    assert r_dec46.json()["declaration_46_no"] == "DEC46-LEG-36"

    db_session.refresh(imp)
    assert imp.form46_no == "DEC46-LEG-36"
    assert imp.progress_percent >= 86.0
    assert imp.current_step_code == "STEP_14"
