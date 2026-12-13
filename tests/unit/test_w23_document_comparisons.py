"""
W2.3 Automated Document Comparisons Tests (G-13, G-14).

Mandatory test scenarios covered:
1. Exact 100% match across Draft B/L, B/L vs Final Invoice, COO/EUR.1, ILAC Inspection, and CargoX Excel.
2. Weight / quantity / currency / HS code discrepancies.
3. Missing fields (material missing blocks; non-material missing warns).
4. Corrupted / empty Excel uploaded file rejected cleanly (HTTP 400).
5. Value normalization: Arabic/Indic numerals, thousand/decimal separators, multi-format dates,
   currency symbols, and configurable currency/weight tolerances via JSON config and SystemParameter.
6. Non-material difference passes approval gate; material difference blocks approval (even with override text).
7. W2.7 Versioning: uses `is_current == True` document version and ignores superseded older version.
8. W1.1 SWIFT rule reuse: detects final invoice exceeding SWIFT total without duplicating logic.
9. RBAC protection (401 / 403 / 200) on all new comparison endpoints.
"""

from datetime import date, datetime, timezone
import io
import json
import os
import uuid
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401
from main import app
from database.database import Base, get_db
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.common.system_parameters import SystemParameter
from modules.currencies.model import Currency
from modules.external_service_providers.model import ExternalServiceProvider
from modules.financial_approval.model import PaymentRequestSession
from modules.import_companies.model import ImportCompany
from modules.import_documentation.doc_comparison_engine import (
    FieldComparisonSpec,
    compare_document_package_service,
    compare_records,
    load_doc_comparison_config,
    normalize_date_str,
    parse_normalized_number,
)
from modules.import_documentation.draft_bl_service import compare_draft_bl_service
from modules.import_documentation.certificate_review_service import compare_coo_service
from modules.import_documentation.model import (
    DraftBLReviewSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_documentation.schemas import (
    COOComparisonRequest,
    DraftBLComparisonRequest,
)
from modules.import_documentation.shipment_document_service import STORAGE_DIR
from modules.import_files.model import ImportFile
from modules.inspection_requests.model import InspectionRequest
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from modules.cargox.cargox_document_service import CargoXStandardInvoiceService
from modules.cargox.excel_invoice_service import (
    generate_standard_invoice_excel_bytes,
    parse_standard_invoice_excel_bytes,
)
from modules.cargox.schemas import StandardInvoiceSessionCreate
from modules.certifications.model import CertificateRecord
from modules.vendor_quality.model import VendorQualityAndPSI
from modules.vendor_quality.service import VendorQualityService


ACID_19 = "7595528271020210010"


@pytest.fixture
def db_session():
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
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


def _auth_headers(db, username: str, role_code: str) -> dict:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.local",
        full_name=username,
        hashed_password="x",
        role=role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "username": user.username, "role": role_code, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_base_shipment(db):
    db.add(Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True))
    company = ImportCompany(
        company_id=1,
        importer_name="Delta Industrial SAE",
        vat_id="100200300",
        registration_number="CR-101",
        address="10th of Ramadan, Egypt",
        country="Egypt",
        importer_id="IMP-01",
        importer_id_expiry=date(2030, 1, 1),
        vat_id_expiry=date(2030, 1, 1),
        registration_expiry=date(2030, 1, 1),
    )
    db.add(company)

    supplier = Supplier(
        supplier_id=1,
        supplier_code="SUP-DE-01",
        company_name="Siemens Mobility GmbH",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id="DE812345678",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich, Germany",
        email="export@siemens.example",
    )
    db.add(supplier)

    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-W23-001",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        acid_number=ACID_19,
        pi_number="INV-W23-100",
        booking_no="BKG-W23-01",
        bl_number="HLCUW230001",
        incoterm_code="FOB",
        estimated_cost_currency="EUR",
        estimated_cost=10000.0,
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        hs_code="85044000",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    po = PurchaseOrder(
        po_id=1,
        po_number="PO-W23-01",
        import_file_id=1,
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=10000.0,
        total_gross_weight_kg=5000.0,
        is_active=True,
    )
    db.add(po)
    db.flush()

    db.add(
        POLineItem(
            po_id=1,
            item_code="INV-DRV-01",
            description_ar="محول تردد صناعي",
            description_en="Industrial Frequency Drive",
            quantity=10.0,
            unit_price=1000.0,
            total_price=10000.0,
            unit_of_measure="PCE",
            gross_weight_kg=5000.0,
            net_weight_kg=4500.0,
            country_of_origin="DE",
        )
    )

    db.add(
        ExternalServiceProvider(
            provider_id=10,
            partner_code="PRV-SGS-01",
            partner_name="SGS",
            partner_type="Inspection Agency",
            is_active=True,
        )
    )
    db.flush()

    db.add(
        InspectionRequest(
            request_code="INSP-W23-01",
            import_file_id=1,
            inspection_body_id=10,
            inspection_body_name="SGS",
            inspection_scope="ILAC_COC",
            standard_specification="ES 13501-1",
            status="Issued",
            is_active=True,
        )
    )
    db.add(
        CertificateRecord(
            certificate_code="CERT-W23-01",
            certificate_type="ILAC_PSI",
            certificate_number="SGS-ILAC-2026-99",
            title="ILAC Conformity Certificate",
            issuing_body="SGS",
            holder_type="SHIPMENT",
            import_file_id=1,
            issue_date=date(2026, 11, 10),
            expiry_date=date(2027, 11, 10),
            is_active=True,
        )
    )
    db.commit()
    return imp


# ── 1. General Engine Normalization, Config & Material vs Non-Material ────────


def test_normalization_arabic_digits_dates_separators_and_currency_tolerance(db_session):
    assert parse_normalized_number("١٬٢٥٠٫٥٠ USD") == pytest.approx(1250.5)
    assert parse_normalized_number("1.250,50 €") == pytest.approx(1250.5)
    assert parse_normalized_number("5,000 kg") == pytest.approx(5000.0)
    assert normalize_date_str("٢٠/١١/٢٠٢٦") == "2026-11-20"
    assert normalize_date_str("20-Nov-2026") == "2026-11-20"
    assert normalize_date_str("2026-11-20T09:15:00Z") == "2026-11-20"

    # Override currency tolerance via DB SystemParameter (configurable without hardcoded scatter)
    db_session.add(SystemParameter(param_key="DOC_COMP_CURRENCY_TOLERANCE_ABS", param_value="2.0", is_active=True))
    db_session.commit()

    specs = [
        FieldComparisonSpec("total_amount", "الإجمالي", "Total Amount", "currency"),
        FieldComparisonSpec("notes", "ملاحظات", "Notes", "fuzzy", is_material=False),
        FieldComparisonSpec("hs_code", "البند الجمركي", "HS Code", "hs_code"),
    ]
    # Difference of 1.50 EUR passes within configured 2.0 tolerance; notes differ (non-material) -> NOT blocked
    res_ok = compare_records(
        specs,
        {"total_amount": 10000.0, "notes": "Original text", "hs_code": "8504.40.00"},
        {"total_amount": "١٠٬٠٠١٫٥٠ EUR", "notes": "Totally different note", "hs_code": "85044000"},
        doc_type="CARGOX_INVOICE",
        db=db_session,
    )
    rows_ok = {r["field_key"]: r for r in res_ok["field_results"]}
    assert rows_ok["total_amount"]["status"] == "MATCH"
    assert rows_ok["hs_code"]["status"] == "MATCH"
    assert rows_ok["notes"]["status"] == "DIFFERENT"
    assert rows_ok["notes"]["is_material"] is False
    assert res_ok["approval_blocked"] is False
    assert res_ok["overall_status"] == "NON_MATERIAL_DIFF"

    # Material field difference + missing material field -> approval_blocked == True
    res_block = compare_records(
        specs,
        {"total_amount": 10000.0, "notes": "Same", "hs_code": "85044000"},
        {"total_amount": 10200.0, "notes": "Same", "hs_code": None},
        doc_type="CARGOX_INVOICE",
        db=db_session,
    )
    rows_blk = {r["field_key"]: r for r in res_block["field_results"]}
    assert rows_blk["total_amount"]["status"] == "DIFFERENT"
    assert rows_blk["hs_code"]["status"] == "MISSING"
    assert res_block["approval_blocked"] is True
    assert res_block["overall_status"] == "MATERIAL_BLOCKED"
    assert len(res_block["blocking_reasons"]) == 2


# ── 2. CargoX Excel Generation, Corrupted/Empty Rejection, and Material Block ──


def test_cargox_excel_corrupt_empty_and_material_approval_block(db_session):
    _seed_base_shipment(db_session)

    # Empty / corrupted Excel uploads must return HTTP 400 (never 500 or silent pass)
    with pytest.raises(HTTPException) as empty_exc:
        parse_standard_invoice_excel_bytes(b"")
    assert empty_exc.value.status_code == 400

    with pytest.raises(HTTPException) as bad_exc:
        parse_standard_invoice_excel_bytes(b"NOT_A_VALID_XLSX_ARCHIVE")
    assert bad_exc.value.status_code == 400

    # Generate official Excel template from system data and compare against itself -> exact match
    excel_bytes = CargoXStandardInvoiceService.generate_excel_template(db_session, 1)
    comp_match = CargoXStandardInvoiceService.compare_uploaded_excel_with_system(db_session, 1, excel_bytes)
    assert comp_match.has_discrepancies is False
    assert comp_match.has_critical_mismatch is False
    assert comp_match.approval_blocked is False

    # Material difference (changed total/price/quantity) -> approval_blocked == True
    modified = comp_match.supplier_data.model_copy(deep=True)
    modified.items[0].quantity = 25.0  # material qty difference
    modified.items[0].total_amount = 25000.0
    modified.subtotal = 25000.0
    modified.total_amount = 25000.0
    bad_excel = generate_standard_invoice_excel_bytes(modified)
    comp_diff = CargoXStandardInvoiceService.compare_uploaded_excel_with_system(db_session, 1, bad_excel)
    assert comp_diff.has_critical_mismatch is True
    assert comp_diff.approval_blocked is True
    assert any("الكمية" in r or "الإجمالي" in r for r in comp_diff.blocking_reasons)

    # Attempt to APPROVE session with material mismatch MUST be blocked even with override_reason!
    with pytest.raises(HTTPException) as blk_exc:
        CargoXStandardInvoiceService.save_or_upsert_session(
            db_session,
            StandardInvoiceSessionCreate(
                import_file_id=1,
                import_file_code="IMP-W23-001",
                acid_number=ACID_19,
                subtotal_amount=25000.0,
                total_amount=25000.0,
                line_items_count=1,
                has_discrepancies=True,
                has_critical_mismatch=True,
                comparison_data={"approval_blocked": True, "blocking_reasons": comp_diff.blocking_reasons},
                discrepancy_override_reason="Manager attempted override",
                status="APPROVED",
            ),
        )
    assert blk_exc.value.status_code == 400
    assert "محظر" in blk_exc.value.detail or "حظر" in blk_exc.value.detail

    # Non-material discrepancy only (has_critical_mismatch=False) passes when override reason provided
    saved_ok = CargoXStandardInvoiceService.save_or_upsert_session(
        db_session,
        StandardInvoiceSessionCreate(
            import_file_id=1,
            import_file_code="IMP-W23-001",
            acid_number=ACID_19,
            subtotal_amount=10000.0,
            total_amount=10000.0,
            line_items_count=1,
            has_discrepancies=True,
            has_critical_mismatch=False,
            discrepancy_override_reason="Non-material port label formatting difference accepted",
            status="APPROVED",
        ),
    )
    assert saved_ok.status == "APPROVED"


# ── 3. W2.7 Current Document Version Selection vs Superseded Version ────────


def test_w27_current_version_used_for_comparison_ignores_old_version(db_session):
    _seed_base_shipment(db_session)

    doc = ShipmentDocumentItem(
        document_code="DOC-W23-01",
        import_file_id=1,
        doc_name="Draft Bill of Lading (B/L)",
        doc_number="HLCUW230001",
        is_active=True,
    )
    db_session.add(doc)
    db_session.flush()

    test_dir = os.path.join(STORAGE_DIR, "w23_test")
    os.makedirs(test_dir, exist_ok=True)
    v1_rel = f"w23_test/bl_v1_{uuid.uuid4().hex[:8]}.txt"
    v2_rel = f"w23_test/bl_v2_{uuid.uuid4().hex[:8]}.txt"
    v1_abs = os.path.join(STORAGE_DIR, v1_rel)
    v2_abs = os.path.join(STORAGE_DIR, v2_rel)

    try:
        with open(v1_abs, "w", encoding="utf-8") as f:
            f.write(
                "BILL OF LADING DRAFT\n"
                "BOOKING NO: BKG-OLD-WRONG\n"
                "ACID: 1111111111111111111\n"
                "CONSIGNEE: WRONG COMPANY\n"
            )
        with open(v2_abs, "w", encoding="utf-8") as f:
            f.write(
                "BILL OF LADING DRAFT\n"
                "SHIPPER: Siemens Mobility GmbH\n"
                "CONSIGNEE: Delta Industrial SAE\n"
                "BOOKING NO: BKG-W23-01\n"
                f"ACID: {ACID_19}\n"
                "GROSS WEIGHT: 5000 KG\n"
            )

        db_session.add(
            ShipmentDocumentVersion(
                document_id=doc.document_id,
                version_number=1,
                file_name="bl_v1.txt",
                file_path=v1_rel,
                file_size_bytes=100,
                is_current=False,
                is_active=True,
            )
        )
        db_session.add(
            ShipmentDocumentVersion(
                document_id=doc.document_id,
                version_number=2,
                file_name="bl_v2.txt",
                file_path=v2_rel,
                file_size_bytes=120,
                is_current=True,
                is_active=True,
            )
        )
        db_session.commit()

        report = compare_document_package_service(
            db_session,
            import_file_id=1,
            doc_type="DRAFT_BL",
            document_id=doc.document_id,
        )
        assert report["version_used"]["version_number"] == 2
        assert report["version_used"]["is_current"] is True
        rows = {r["field_key"]: r for r in report["field_results"]}
        assert rows["acid_number"]["status"] == "MATCH"
        assert rows["booking_no"]["status"] == "MATCH"
    finally:
        for p in (v1_abs, v2_abs):
            if os.path.isfile(p):
                os.remove(p)


# ── 4. COO / EUR.1 / ILAC / B/L-vs-Invoice & W1.1 SWIFT Coverage ──────────────


def test_coo_eur1_ilac_and_bl_invoice_with_w11_swift_integration(db_session):
    _seed_base_shipment(db_session)

    # COO with Arabic/Indic numerals within 0.5% weight tolerance -> passes
    coo_res = compare_coo_service(
        db_session,
        COOComparisonRequest(
            import_file_id=1,
            certificate_type="EUR.1",
            draft_fields={
                "exporter_name": "Siemens Mobility GmbH",
                "importer_name": "Delta Industrial SAE",
                "country_of_origin": "Germany",
                "destination_country": "Egypt",
                "invoice_number": "INV-W23-100",
                "total_gross_weight_kg": "٥٬٠١٠٫٠٠",
            },
        ),
    )
    assert coo_res["has_critical_mismatch"] is False

    # ILAC comparison via VendorQualityService using W2.7 CertificateRecord
    ilac_ok = VendorQualityService(db_session).compare_ilac_certificate(
        1,
        actual_fields={
            "inspection_agency": "SGS",
            "regulatory_authority": "GOEIC",
            "importer_name": "Delta Industrial SAE",
            "exporter_name": "Siemens Mobility GmbH",
            "invoice_number": "INV-W23-100",
            "certificate_number": "SGS-ILAC-2026-99",
            "country_of_origin": "Germany",
            "acid_number": ACID_19,
        },
    )
    assert ilac_ok["approval_blocked"] is False
    assert ilac_ok["overall_status"] == "MATCH"

    # W1.1 rule check: add SWIFT transfer of 8,000 EUR, compare final invoice of 10,000 EUR -> BLOCKED
    db_session.add(
        PaymentRequestSession(
            payment_code="PAY-W23-01",
            title="Supplier Balance Payment",
            import_file_id=1,
            supplier_id=1,
            supplier_name="Siemens Mobility GmbH",
            payment_type="Against B/L",
            requested_amount=8000.0,
            currency_code="EUR",
            exchange_rate=52.0,
            requested_amount_egp=416000.0,
            due_date=date(2026, 11, 20),
            status="Paid",
            swift_transferred_amount=8000.0,
            swift_transferred_currency="EUR",
            swift_reference_no="SWF-W23-01",
            is_active=True,
        )
    )
    db_session.commit()

    bl_inv_report = compare_document_package_service(
        db_session,
        import_file_id=1,
        doc_type="BL_VS_FINAL_INVOICE",
        actual_fields={
            "acid_number": ACID_19,
            "shipper": "Siemens Mobility GmbH",
            "consignee": "Delta Industrial SAE",
            "importer_tax_id": "100200300",
            "invoice_number": "INV-W23-100",
            "currency_code": "EUR",
            "total_amount": 10000.0,
            "total_gross_weight_kg": 5000.0,
            "hs_code": "85044000",
        },
    )
    assert bl_inv_report["approval_blocked"] is True
    assert any("W1.1" in r or "السويفت" in r for r in bl_inv_report["blocking_reasons"])


# ── 5. RBAC Enforcement (401 / 403 / 200) on New Comparison Endpoints ─────────


def test_w23_new_comparison_endpoints_enforce_rbac(client, db_session):
    _seed_base_shipment(db_session)

    assert client.get("/api/v1/import-documentation/comparisons/config").status_code == 401
    assert client.post("/api/v1/import-documentation/comparisons/run", json={"import_file_id": 1, "doc_type": "DRAFT_BL"}).status_code == 401
    assert client.post("/api/v1/vendor-quality/ilac/compare?import_file_id=1", json={}).status_code == 401
    assert client.post("/api/v1/cargox/standard-invoice/compare-excel/1").status_code == 401

    finance_headers = _auth_headers(db_session, "fin_w23", "FINANCE_OFFICER")
    assert client.get("/api/v1/import-documentation/comparisons/config", headers=finance_headers).status_code == 403
    assert client.post("/api/v1/import-documentation/comparisons/run", headers=finance_headers, json={"import_file_id": 1, "doc_type": "DRAFT_BL"}).status_code == 403

    no_perm_role = Role(role_code="RESTRICTED_W23", name_en="Restricted", name_ar="مقيد", is_active=True)
    db_session.add(no_perm_role)
    db_session.commit()
    restricted_headers = _auth_headers(db_session, "noperm_w23", "RESTRICTED_W23")
    assert client.post("/api/v1/vendor-quality/ilac/compare?import_file_id=1", headers=restricted_headers, json={}).status_code == 403
    assert client.post("/api/v1/cargox/standard-invoice/compare-excel/1", headers=restricted_headers).status_code == 403

    logistics_headers = _auth_headers(db_session, "log_w23", "LOGISTICS_OPERATOR")
    cfg_res = client.get("/api/v1/import-documentation/comparisons/config", headers=logistics_headers)
    assert cfg_res.status_code == 200
    assert "material_fields" in cfg_res.json()

    run_res = client.post(
        "/api/v1/import-documentation/comparisons/run",
        headers=logistics_headers,
        json={"import_file_id": 1, "doc_type": "EUR1", "actual_fields": {"exporter_name": "Siemens Mobility GmbH"}},
    )
    assert run_res.status_code == 200
    assert run_res.json()["doc_type"] == "EUR1"

    excel_bytes = CargoXStandardInvoiceService.generate_excel_template(db_session, 1)
    assert (
        client.post(
            "/api/v1/cargox/standard-invoice/compare-excel/1",
            headers=logistics_headers,
            files={"file": ("invoice.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        ).status_code
        == 403
    )

    customs_headers = _auth_headers(db_session, "cus_w23", "CUSTOMS_OFFICER")
    cx_res = client.post(
        "/api/v1/cargox/standard-invoice/compare-excel/1",
        headers=customs_headers,
        files={"file": ("invoice.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert cx_res.status_code == 200
    assert cx_res.json()["approval_blocked"] is False

    ilac_res = client.post(
        "/api/v1/vendor-quality/ilac/compare?import_file_id=1",
        headers=logistics_headers,
        json={"inspection_agency": "SGS"},
    )
    assert ilac_res.status_code == 200
    assert ilac_res.json()["doc_type"] == "ILAC_INSPECTION"
