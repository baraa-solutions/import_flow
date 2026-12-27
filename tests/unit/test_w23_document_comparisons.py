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
from modules.audit_logs.model import AuditLog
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
from modules.import_documentation.invoice_bl_match_service import extract_and_match_invoice_bl_service
from modules.import_documentation.model import (
    DraftBLReviewSession,
    ShipmentDocumentItem,
    ShipmentDocumentVersion,
)
from modules.import_documentation.schemas import (
    COOComparisonRequest,
    DraftBLComparisonRequest,
    DraftBLReviewCreate,
    InvoiceBLExtractAndMatchRequest,
)
from modules.import_documentation.shipment_document_service import STORAGE_DIR
from modules.customs_tariff.model import CustomsTariff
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

    tariff = CustomsTariff(
        hs_code="85044000",
        hs_description="Static Converters",
        is_active=True,
    )
    db.add(tariff)
    db.flush()

    db.add(
        POLineItem(
            po_id=1,
            item_code="INV-DRV-01",
            tariff_id=tariff.tariff_id,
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
        FieldComparisonSpec("notes", "ملاحظات", "Notes", "text", is_material=False),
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
                supplier_invoice_data=modified.model_dump(),
                has_discrepancies=True,
                has_critical_mismatch=True,
                comparison_data={"approval_blocked": True, "blocking_reasons": comp_diff.blocking_reasons},
                discrepancy_override_reason="Manager attempted override",
                status="APPROVED",
            ),
        )
    assert blk_exc.value.status_code == 400
    assert "محظر" in blk_exc.value.detail or "حظر" in blk_exc.value.detail

    # Approving without supplier_invoice_data MUST fail closed (HTTP 400)
    with pytest.raises(HTTPException) as missing_exc:
        CargoXStandardInvoiceService.save_or_upsert_session(
            db_session,
            StandardInvoiceSessionCreate(
                import_file_id=1,
                import_file_code="IMP-W23-001",
                acid_number=ACID_19,
                subtotal_amount=10000.0,
                total_amount=10000.0,
                line_items_count=1,
                has_discrepancies=False,
                has_critical_mismatch=False,
                status="APPROVED",
            ),
        )
    assert missing_exc.value.status_code == 400

    # Clean match with real supplier_invoice_data (and differing informational notes) -> APPROVED
    clean_sup = comp_match.supplier_data.model_copy(deep=True)
    saved_ok = CargoXStandardInvoiceService.save_or_upsert_session(
        db_session,
        StandardInvoiceSessionCreate(
            import_file_id=1,
            import_file_code="IMP-W23-001",
            acid_number=ACID_19,
            subtotal_amount=10000.0,
            total_amount=10000.0,
            line_items_count=1,
            supplier_invoice_data=clean_sup.model_dump(),
            notes="Different free-text internal note does not block",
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

    # W2.3 strict zero-tolerance: Arabic numeral 5,010.00 vs 5,000.00 (0.2%) is flagged as MISMATCH_MINOR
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
    coo_rows = {r["field_key"]: r for r in coo_res["comparison_matrix"]}
    assert coo_rows["total_gross_weight_kg"]["match_status"] == "MISMATCH_MINOR"
    assert coo_rows["total_gross_weight_kg"]["details_params"]["match_pct"] == 99.8

    # Exact Arabic/Indic weight matches strictly
    coo_exact = compare_coo_service(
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
                "total_gross_weight_kg": "٥٬٠٠٠٫٠٠",
            },
        ),
    )
    exact_rows = {r["field_key"]: r for r in coo_exact["comparison_matrix"]}
    assert exact_rows["total_gross_weight_kg"]["match_status"] == "MATCH"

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
            "standard_specification": "ES 13501-1",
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


# ── 6. W2.3 Hardening Behavioral, Config, W1.1 SWIFT, & Security Gate Tests ───


def test_w23_zero_tolerance_exact_party_container_set_and_material_fields(db_session):
    _seed_base_shipment(db_session)

    # 6a. 0.01 difference in total_amount MUST fail and block
    res_cent = compare_records(
        [FieldComparisonSpec("total_amount", "الإجمالي النهائي", "Total Amount", "currency")],
        {"total_amount": 10000.00},
        {"total_amount": 10000.01},
        doc_type="CARGOX_INVOICE",
        db=db_session,
    )
    row_cent = res_cent["field_results"][0]
    assert row_cent["status"] == "DIFFERENT"
    assert row_cent["is_material"] is True
    assert res_cent["approval_blocked"] is True
    assert "10000.0" in row_cent["reason"] and "10000.01" in row_cent["reason"]

    # 6b. Exact party matching: no substring containment ("Al Noor" vs "Al Noor Chemicals") and no fuzzy ("China Steel Corp" vs "China Steels Corp")
    party_specs = [
        FieldComparisonSpec("shipper", "الشاحن", "Shipper", "text"),
        FieldComparisonSpec("consignee", "المستورد", "Consignee", "text"),
        FieldComparisonSpec("exporter_name", "المصدر", "Exporter", "text"),
    ]
    res_party = compare_records(
        party_specs,
        {"shipper": "Al Noor", "consignee": "China Steel Corp", "exporter_name": "  Al   Noor Corp  "},
        {"shipper": "Al Noor Chemicals", "consignee": "China Steels Corp", "exporter_name": "al noor corp"},
        doc_type="DRAFT_BL",
        db=db_session,
    )
    rows_party = {r["field_key"]: r for r in res_party["field_results"]}
    assert rows_party["shipper"]["status"] == "DIFFERENT"
    assert rows_party["shipper"]["is_material"] is True
    assert rows_party["consignee"]["status"] == "DIFFERENT"
    assert rows_party["consignee"]["is_material"] is True
    assert rows_party["exporter_name"]["status"] == "MATCH"  # whitespace + casefold normalization preserved
    assert res_party["approval_blocked"] is True

    # 6c. Container set match: swapped order matches, 1 changed container -> DIFFERENT + blocked
    c_spec = [FieldComparisonSpec("container_summary", "بيان الحاويات", "Containers", "container_set")]
    res_c_ok = compare_records(
        c_spec,
        {"container_summary": "MSCU1234567; MSCU7654321"},
        {"container_summary": "MSCU7654321, mscu1234567"},
        doc_type="DRAFT_BL",
        db=db_session,
    )
    assert res_c_ok["field_results"][0]["status"] == "MATCH"

    res_c_bad = compare_records(
        c_spec,
        {"container_summary": "MSCU1234567; MSCU7654321"},
        {"container_summary": "MSCU1234567; MSCU0000000"},
        doc_type="DRAFT_BL",
        db=db_session,
    )
    assert res_c_bad["field_results"][0]["status"] == "DIFFERENT"
    assert res_c_bad["field_results"][0]["is_material"] is True
    assert res_c_bad["approval_blocked"] is True

    # 6d. Newly promoted material fields (pol, pod, vessel_name, voyage_number, incoterm, freight_terms, marks_and_numbers, seller_city_code, standard_specification)
    newly_material = [
        ("vessel_name", "DRAFT_BL", "MSC OSCAR", "MSC ALTAIR"),
        ("pod", "DRAFT_BL", "Alexandria", "Sokhna"),
        ("pol", "COO", "Hamburg", "Bremen"),
        ("voyage_number", "DRAFT_BL", "V101", "V102"),
        ("incoterm", "CARGOX_INVOICE", "FOB", "CIF"),
        ("freight_terms", "DRAFT_BL", "PREPAID", "COLLECT"),
        ("marks_and_numbers", "COO", "MK-100", "MK-200"),
        ("seller_city_code", "CARGOX_INVOICE", "DEMUC", "DEBER"),
        ("standard_specification", "ILAC_INSPECTION", "ES 13501-1", "ES 9999"),
    ]
    for fkey, dtype, exp_v, act_v in newly_material:
        r = compare_records(
            [FieldComparisonSpec(fkey, fkey, fkey, "text")],
            {fkey: exp_v},
            {fkey: act_v},
            doc_type=dtype,
            db=db_session,
        )
        assert r["field_results"][0]["status"] == "DIFFERENT", fkey
        assert r["field_results"][0]["is_material"] is True, fkey
        assert r["approval_blocked"] is True, fkey

    # 6e. Arabic digits == English digits; different `notes` NEVER blocks CargoX invoice
    res_ar = compare_records(
        [
            FieldComparisonSpec("total_amount", "الإجمالي", "Total", "currency"),
            FieldComparisonSpec("invoice_date", "التاريخ", "Date", "date"),
        ],
        {"total_amount": 10000.0, "invoice_date": "2026-11-20"},
        {"total_amount": "١٠٬٠٠٠٫٠٠ EUR", "invoice_date": "٢٠/١١/٢٠٢٦"},
        doc_type="CARGOX_INVOICE",
        db=db_session,
    )
    assert res_ar["overall_status"] == "MATCH"

    snap = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    comp_notes = CargoXStandardInvoiceService.compare_invoices(db_session, 1, snap.model_copy(deep=True))
    assert comp_notes.approval_blocked is False
    assert comp_notes.has_discrepancies is False
    sys_gw = snap.gross_weight or sum(i.gross_weight_kg for i in snap.items)
    sys_nw = snap.net_weight or sum(i.net_weight_kg for i in snap.items)
    cfg_notes_report = compare_document_package_service(
        db_session,
        import_file_id=1,
        doc_type="CARGOX_INVOICE",
        actual_fields={
            "acid_number": snap.acid_number,
            "seller_name": snap.seller_name,
            "buyer_name": snap.buyer_name,
            "seller_tax_id": snap.seller_tax_id,
            "buyer_tax_id": snap.buyer_tax_id,
            "seller_city_code": snap.seller_city_code,
            "currency_code": snap.currency_code,
            "incoterm": snap.incoterm,
            "origin_port": snap.origin_port,
            "destination_port": snap.destination_port,
            "subtotal": snap.subtotal,
            "total_amount": snap.total_amount,
            "invoice_number": snap.invoice_number,
            "invoice_date": snap.invoice_date,
            "gross_weight": sys_gw,
            "net_weight": sys_nw,
            "hs_code": snap.items[0].hs_code,
            "quantity": snap.items[0].quantity,
            "unit_price": snap.items[0].unit_price,
            "notes": "Completely different free-text comment ignored by engine",
        },
    )
    assert all(row["field_key"] != "notes" for row in cfg_notes_report["field_results"])
    assert cfg_notes_report["approval_blocked"] is False


def test_w23_config_code_defaults_missing_file_and_optional_override(db_session, tmp_path, monkeypatch):
    # 1. Missing config file falls back cleanly to complete Python defaults (all 6 doc types + zero tolerances)
    missing_path = tmp_path / "does_not_exist.json"
    monkeypatch.setenv("DOC_COMPARISON_CONFIG_PATH", str(missing_path))
    cfg_missing = load_doc_comparison_config(db_session)
    assert cfg_missing["currency_tolerance_abs"] == 0.0
    assert cfg_missing["weight_tolerance_pct"] == 0.0
    assert cfg_missing["qty_tolerance_abs"] == 0.0
    assert set(cfg_missing["doc_type_material_overrides"].keys()) == {
        "DRAFT_BL",
        "BL_VS_FINAL_INVOICE",
        "COO",
        "EUR1",
        "ILAC_INSPECTION",
        "CARGOX_INVOICE",
    }

    res_missing = compare_records(
        [FieldComparisonSpec("total_amount", "الإجمالي", "Total", "currency")],
        {"total_amount": 100.00},
        {"total_amount": 100.01},
        doc_type="CARGOX_INVOICE",
        config=cfg_missing,
    )
    assert res_missing["approval_blocked"] is True

    # 2. Existing override file overrides default tolerances when present
    override_file = tmp_path / "override.json"
    override_file.write_text(json.dumps({"currency_tolerance_abs": 1.25}), encoding="utf-8")
    monkeypatch.setenv("DOC_COMPARISON_CONFIG_PATH", str(override_file))
    cfg_override = load_doc_comparison_config(db_session)
    assert cfg_override["currency_tolerance_abs"] == pytest.approx(1.25)
    assert "CARGOX_INVOICE" in cfg_override["doc_type_material_overrides"]


def test_w23_w11_swift_zero_tolerance_001_blocks_every_path(db_session):
    _seed_base_shipment(db_session)
    db_session.add(
        PaymentRequestSession(
            payment_code="PAY-W23-001CENT",
            title="Full Transfer",
            import_file_id=1,
            supplier_id=1,
            supplier_name="Siemens Mobility GmbH",
            payment_type="Against B/L",
            requested_amount=10000.00,
            currency_code="EUR",
            exchange_rate=52.0,
            requested_amount_egp=520000.00,
            due_date=date(2026, 11, 20),
            status="Paid",
            swift_transferred_amount=10000.00,
            swift_transferred_currency="EUR",
            swift_reference_no="SWF-W23-001",
            is_active=True,
        )
    )
    db_session.commit()

    # 1. CARGOX_INVOICE with 0.01 over SWIFT
    snap = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    cx_report = compare_document_package_service(
        db_session,
        import_file_id=1,
        doc_type="CARGOX_INVOICE",
        actual_fields={
            "acid_number": snap.acid_number,
            "seller_name": snap.seller_name,
            "buyer_name": snap.buyer_name,
            "seller_tax_id": snap.seller_tax_id,
            "buyer_tax_id": snap.buyer_tax_id,
            "seller_city_code": snap.seller_city_code,
            "currency_code": "EUR",
            "incoterm": snap.incoterm,
            "origin_port": snap.origin_port,
            "destination_port": snap.destination_port,
            "subtotal": 10000.01,
            "total_amount": 10000.01,
            "invoice_number": snap.invoice_number,
            "invoice_date": snap.invoice_date,
            "gross_weight": snap.gross_weight,
            "net_weight": snap.net_weight,
            "hs_code": snap.items[0].hs_code,
            "quantity": snap.items[0].quantity,
            "unit_price": snap.items[0].unit_price,
        },
    )
    assert cx_report["approval_blocked"] is True
    assert any("W1.1" in r for r in cx_report["blocking_reasons"])

    # 2. BL_VS_FINAL_INVOICE with 0.01 over SWIFT
    bl_report = compare_document_package_service(
        db_session,
        import_file_id=1,
        doc_type="BL_VS_FINAL_INVOICE",
        actual_fields={"currency_code": "EUR", "total_amount": 10000.01},
    )
    assert bl_report["approval_blocked"] is True
    assert any("W1.1" in r for r in bl_report["blocking_reasons"])

    # 3. invoice_bl_match_service with 0.01 over SWIFT
    match_res = extract_and_match_invoice_bl_service(
        db_session,
        InvoiceBLExtractAndMatchRequest(
            import_file_id=1,
            invoice_fields={"currency": "EUR", "total_amount": 10000.01, "invoice_number": "INV-W23-100"},
            bl_fields={"booking_no": "BKG-W23-01", "acid_number": ACID_19},
        ),
    )
    assert match_res.is_safe_for_certification is False
    assert match_res.critical_discrepancies_count >= 1
    assert any(r.item_code == "SWIFT_COVERAGE" and r.severity == "BLOCKING" for r in match_res.comparison_matrix)


def test_w23_cargox_server_gate_bypass_blocked_and_manager_exception_audit_flow(client, db_session):
    _seed_base_shipment(db_session)
    from modules.users.model import Permission, RolePermission

    # Custom role with cargox_nafeza.manage ONLY (WITHOUT import_documentation.approve)
    manage_only_role = Role(role_code="CARGOX_OPERATOR_ONLY", name_en="CargoX Operator", name_ar="مشغل كارجو إكس", is_active=True)
    db_session.add(manage_only_role)
    db_session.flush()
    for pcode in ("cargox_nafeza.view", "cargox_nafeza.manage"):
        perm = db_session.query(Permission).filter(Permission.permission_code == pcode).one()
        db_session.add(RolePermission(role_id=manage_only_role.role_id, permission_id=perm.permission_id))
    db_session.commit()

    op_headers = _auth_headers(db_session, "cx_only_user", "CARGOX_OPERATOR_ONLY")
    gm_headers = _auth_headers(db_session, "gm_w23", "GENERAL_MANAGER")

    snap = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    mismatched_sup = snap.model_copy(deep=True)
    mismatched_sup.total_amount = round(snap.total_amount + 0.01, 2)

    # 1. Bypass attempt: POST APPROVED with forged false flags & approval_blocked=False -> 400
    forged_resp = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=op_headers,
        json={
            "import_file_id": 1,
            "import_file_code": "IMP-W23-001",
            "acid_number": ACID_19,
            "subtotal_amount": snap.subtotal,
            "total_amount": mismatched_sup.total_amount,
            "line_items_count": len(mismatched_sup.items),
            "supplier_invoice_data": mismatched_sup.model_dump(),
            "comparison_data": {"approval_blocked": False, "blocking_reasons": []},
            "has_discrepancies": False,
            "has_critical_mismatch": False,
            "status": "APPROVED",
        },
    )
    assert forged_resp.status_code == 400

    # 2. DRAFT saved WITHOUT supplier_invoice_data -> PUT status=APPROVED fails closed (400)
    draft_no_comp = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=op_headers,
        json={
            "import_file_id": 1,
            "import_file_code": "IMP-W23-001",
            "acid_number": ACID_19,
            "subtotal_amount": snap.subtotal,
            "total_amount": snap.total_amount,
            "line_items_count": 1,
            "status": "DRAFT",
        },
    )
    assert draft_no_comp.status_code == 200
    session_id = draft_no_comp.json()["session_id"]

    put_no_comp = client.put(
        f"/api/v1/cargox/standard-invoice/session/{session_id}/status",
        headers=op_headers,
        json={"status": "APPROVED"},
    )
    assert put_no_comp.status_code == 400

    # 3. Save UNDER_REVIEW with mismatched supplier data (server overrides client false booleans!)
    under_rev = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=op_headers,
        json={
            "import_file_id": 1,
            "import_file_code": "IMP-W23-001",
            "acid_number": ACID_19,
            "subtotal_amount": snap.subtotal,
            "total_amount": mismatched_sup.total_amount,
            "line_items_count": len(mismatched_sup.items),
            "supplier_invoice_data": mismatched_sup.model_dump(),
            "has_discrepancies": False,
            "has_critical_mismatch": False,
            "status": "UNDER_REVIEW",
        },
    )
    assert under_rev.status_code == 200
    assert under_rev.json()["has_critical_mismatch"] is True
    assert under_rev.json()["has_discrepancies"] is True

    # 4. User WITHOUT import_documentation.approve requesting material exception -> 403
    unauth_exc = client.post(
        f"/api/v1/cargox/standard-invoice/session/{session_id}/material-exception",
        headers=op_headers,
        json={"reason": "Trying to self-approve deviation without approve permission"},
    )
    assert unauth_exc.status_code == 403

    # 5. Manager WITH import_documentation.approve logs exception -> 200 + AuditLog created
    mgr_exc = client.post(
        f"/api/v1/cargox/standard-invoice/session/{session_id}/material-exception",
        headers=gm_headers,
        json={"reason": "GM approved 0.01 rounding delta on commercial invoice"},
    )
    assert mgr_exc.status_code == 200
    assert mgr_exc.json()["comparison_data"]["manager_exception"]["approved_by"] == "gm_w23"

    audit_row = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "CargoXStandardInvoiceReviewSession",
            AuditLog.entity_id == session_id,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
    )
    assert audit_row is not None
    assert audit_row.performed_by == "gm_w23"
    assert "total_amount" in audit_row.new_values

    # 6. Now PUT status=APPROVED passes cleanly!
    approve_ok = client.put(
        f"/api/v1/cargox/standard-invoice/session/{session_id}/status",
        headers=op_headers,
        json={"status": "APPROVED"},
    )
    assert approve_ok.status_code == 200
    assert approve_ok.json()["status"] == "APPROVED"

    # 7. Tampering supplier invoice after exception invalidates the exception fingerprint -> rejected 400
    tampered_sup = snap.model_copy(deep=True)
    tampered_sup.total_amount = round(snap.total_amount + 50.0, 2)
    tampered_resp = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=op_headers,
        json={
            "import_file_id": 1,
            "import_file_code": "IMP-W23-001",
            "acid_number": ACID_19,
            "subtotal_amount": snap.subtotal,
            "total_amount": tampered_sup.total_amount,
            "line_items_count": len(tampered_sup.items),
            "supplier_invoice_data": tampered_sup.model_dump(),
            "status": "APPROVED",
        },
    )
    assert tampered_resp.status_code == 400


# ── 6. FIX-W2.3-b: Manager Exception Authority & Zero-Tolerance Gates Across All 5 Paths ──


def _seed_role_headers(db_session, username: str, role_code: str, extra_perms: tuple[str, ...] = ()):
    from modules.users.model import Permission, RolePermission

    role = db_session.query(Role).filter(Role.role_code == role_code).first()
    if not role:
        role = Role(role_code=role_code, name_en=role_code, name_ar=role_code, is_active=True)
        db_session.add(role)
        db_session.flush()
    for pcode in extra_perms:
        perm = db_session.query(Permission).filter(Permission.permission_code == pcode).first()
        if not perm:
            perm = Permission(permission_code=pcode, module_name="customs", description=pcode, is_active=True)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == role.role_id, RolePermission.permission_id == perm.permission_id)
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
    db_session.commit()
    return _auth_headers(db_session, username, role_code)


def test_w23b_cargox_exception_role_authority_short_reason_same_editor_and_excel_size_limit(client, db_session):
    _seed_base_shipment(db_session)
    officer_headers = _seed_role_headers(
        db_session,
        "officer_cx_w23b",
        "CUSTOMS_OFFICER",
        extra_perms=("cargox_nafeza.view", "cargox_nafeza.manage", "import_documentation.approve"),
    )
    gm_headers = _auth_headers(db_session, "gm_cx_w23b", "GENERAL_MANAGER")

    admin_headers = _auth_headers(db_session, "admin_cx_w23b", "ADMIN")

    snap = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    # Similar party name (seller_name) -> must block
    sim_sup = snap.model_copy(deep=True)
    sim_sup.seller_name = "Siemens Mobility Ltd"

    under_rev = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=admin_headers,  # ADMIN is ALSO last editor
        json={
            "import_file_id": 1,
            "import_file_code": "IMP-W23-001",
            "acid_number": ACID_19,
            "subtotal_amount": snap.subtotal,
            "total_amount": sim_sup.total_amount,
            "line_items_count": len(sim_sup.items),
            "supplier_invoice_data": sim_sup.model_dump(),
            "status": "UNDER_REVIEW",
        },
    )
    assert under_rev.status_code == 200, under_rev.text
    assert under_rev.json()["has_critical_mismatch"] is True
    sid = under_rev.json()["session_id"]

    # Plain override_reason without exception -> 400
    assert client.put(
        f"/api/v1/cargox/standard-invoice/session/{sid}/status",
        headers=officer_headers,
        json={"status": "APPROVED", "override_reason": "Trying plain override reason without authority"},
    ).status_code == 400

    # Officer holding cargox_nafeza.manage + import_documentation.approve (not manager / smart_checklists.override) -> 403
    assert client.post(
        f"/api/v1/cargox/standard-invoice/session/{sid}/material-exception",
        headers=officer_headers,
        json={"reason": "Officer self-exception attempt"},
    ).status_code == 403

    # GM with short reason (< 5 chars) -> 400 or 422
    assert client.post(
        f"/api/v1/cargox/standard-invoice/session/{sid}/material-exception",
        headers=gm_headers,
        json={"reason": "ok"},
    ).status_code in (400, 422)

    # ADMIN (who was also last editor) with valid reason -> 200 + AuditLog records same_as_last_editor=True
    gm_ok = client.post(
        f"/api/v1/cargox/standard-invoice/session/{sid}/material-exception",
        headers=admin_headers,
        json={"reason": "Manager approved legal suffix variation on CargoX invoice"},
    )
    assert gm_ok.status_code == 200, gm_ok.text
    audit_row = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "CargoXStandardInvoiceReviewSession",
            AuditLog.entity_id == sid,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
    )
    assert audit_row is not None
    assert audit_row.performed_by == "admin_cx_w23b"
    audit_payload = json.loads(audit_row.new_values) if isinstance(audit_row.new_values, str) else audit_row.new_values
    assert audit_payload.get("same_as_last_editor") is True

    # Also verify GENERAL_MANAGER role (non-editor) is authorized
    clean_or_gm_res = client.post(
        f"/api/v1/cargox/standard-invoice/session/{sid}/material-exception",
        headers=gm_headers,
        json={"reason": "GM re-confirmed exception acceptance"},
    )
    assert clean_or_gm_res.status_code == 200, clean_or_gm_res.text

    assert client.put(
        f"/api/v1/cargox/standard-invoice/session/{sid}/status",
        headers=officer_headers,
        json={"status": "APPROVED"},
    ).status_code == 200

    # Clean exact match passes without exception (on a fresh clean file 2)
    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-W23-002",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        pi_number="INV-W23-200",
        acid_number="7595528271029310029",
        hs_code="85044000",
        estimated_cost_currency="EUR",
        estimated_cost=10000.0,
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        is_active=True,
    )
    db_session.add(imp2)
    db_session.flush()
    db_session.add(
        PurchaseOrder(
            po_id=2,
            po_number="PO-W23-02",
            import_file_id=2,
            project_id=1,
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
            currency_id=1,
            total_amount_fob=10000.0,
            total_gross_weight_kg=5000.0,
            is_active=True,
        )
    )
    db_session.flush()
    tariff = db_session.query(CustomsTariff).filter(CustomsTariff.hs_code == "85044000").one()
    db_session.add(
        POLineItem(
            po_id=2,
            item_code="INV-DRV-02",
            tariff_id=tariff.tariff_id,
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
    db_session.commit()
    snap2 = CargoXStandardInvoiceService.build_system_snapshot(db_session, 2)
    clean_cx = client.post(
        "/api/v1/cargox/standard-invoice/session",
        headers=officer_headers,
        json={
            "import_file_id": 2,
            "import_file_code": "IMP-W23-002",
            "acid_number": "7595528271029310029",
            "subtotal_amount": snap2.subtotal,
            "total_amount": snap2.total_amount,
            "line_items_count": len(snap2.items),
            "supplier_invoice_data": snap2.model_dump(),
            "status": "APPROVED",
        },
    )
    assert clean_cx.status_code == 200
    assert clean_cx.json()["status"] == "APPROVED"

    # Excel file upload > 20 MB returns 413 Payload Too Large
    oversized = b"X" * (20 * 1024 * 1024 + 1)
    big_res = client.post(
        "/api/v1/cargox/standard-invoice/compare-excel/1",
        headers=gm_headers,
        files={"file": ("huge.xlsx", io.BytesIO(oversized), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert big_res.status_code == 413


def test_w23b_coo_eur1_all_exception_gate_scenarios(client, db_session):
    _seed_base_shipment(db_session)
    officer_headers = _seed_role_headers(
        db_session,
        "officer_coo_w23b",
        "CUSTOMS_OFFICER",
        extra_perms=("import_documentation.view", "import_documentation.upload", "import_documentation.approve"),
    )
    gm_headers = _auth_headers(db_session, "gm_coo_w23b", "GENERAL_MANAGER")

    clean_draft = {
        "exporter_reg_id": "DE812345678",
        "exporter_name": "Siemens Mobility GmbH",
        "importer_name": "Delta Industrial SAE",
        "country_of_origin": "Germany",
        "destination_country": "Egypt",
        "invoice_number": "INV-W23-100",
        "total_gross_weight_kg": 5000.0,
        "qty_pkg": 100,
        "hs_code": "85044000",
        "acid_number": ACID_19,
        "pol": "Hamburg",
        "pod": "Alexandria",
        "certificate_type": "EUR.1",
        "preferential_trade_between": "EU and Egypt",
        "remarks": "REVISED RULES",
    }

    # 1. Missing field (hs_code omitted) -> 400
    missing_draft = dict(clean_draft)
    missing_draft.pop("hs_code")
    assert client.post(
        "/api/v1/import-documentation/coo",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "certificate_type": "EUR.1",
            "certificate_number": "EUR1-MISS-1",
            "country_of_origin": "Germany",
            "status": "Approved",
            "draft_input_data": missing_draft,
        },
    ).status_code == 400

    # 2. Similar party names (Siemens Mobility Ltd vs GmbH) + plain override_reason -> 400
    similar_draft = {**clean_draft, "exporter_name": "Siemens Mobility Ltd"}
    assert client.post(
        "/api/v1/import-documentation/coo",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "certificate_type": "EUR.1",
            "certificate_number": "EUR1-SIM-1",
            "country_of_origin": "Germany",
            "status": "Approved",
            "override_reason": "Plain override reason should not approve",
            "draft_input_data": similar_draft,
        },
    ).status_code == 400

    # 3. Officer trying manager_override=True -> 403
    assert client.post(
        "/api/v1/import-documentation/coo",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "certificate_type": "EUR.1",
            "certificate_number": "EUR1-SIM-2",
            "country_of_origin": "Germany",
            "status": "Approved",
            "manager_override": True,
            "override_reason": "Officer override attempt",
            "draft_input_data": similar_draft,
        },
    ).status_code == 403

    # 4. Non-approved review save (Correction Requested) with discrepancy succeeds cleanly
    corr_res = client.post(
        "/api/v1/import-documentation/coo",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "certificate_type": "EUR.1",
            "certificate_number": "EUR1-CORR-1",
            "country_of_origin": "Germany",
            "status": "Correction Requested",
            "draft_input_data": similar_draft,
        },
    )
    assert corr_res.status_code == 201
    assert corr_res.json()["status"] == "Correction Requested"
    coo_id = corr_res.json()["coo_review_id"]

    # 5. Officer trying /coo/{id}/material-exception -> 403; GM with short reason -> 400
    assert client.post(
        f"/api/v1/import-documentation/coo/{coo_id}/material-exception",
        headers=officer_headers,
        json={"reason": "Officer self-exception attempt on COO"},
    ).status_code == 403

    assert client.post(
        f"/api/v1/import-documentation/coo/{coo_id}/material-exception",
        headers=gm_headers,
        json={"reason": "no"},
    ).status_code == 400

    # 6. GM with valid reason -> 200 + AuditLog written
    gm_ok = client.post(
        f"/api/v1/import-documentation/coo/{coo_id}/material-exception",
        headers=gm_headers,
        json={"reason": "GM accepted shipper legal suffix variance on EUR.1"},
    )
    assert gm_ok.status_code == 200
    assert gm_ok.json()["status"] in ("Approved", "Discrepancy_Accepted")
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "CertificateOfOriginReviewSession",
            AuditLog.entity_id == coo_id,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
        is not None
    )

    # 7. Clean COO passes without manager_override on a separate file
    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-W23-COO-CLEAN",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        pi_number="INV-W23-200",
        acid_number="7595528271029310029",
        hs_code="85044000",
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        is_active=True,
    )
    db_session.add(imp2)
    db_session.commit()
    clean_res = client.post(
        "/api/v1/import-documentation/coo",
        headers=officer_headers,
        json={
            "import_file_id": 2,
            "certificate_type": "EUR.1",
            "certificate_number": "EUR1-CLEAN-2",
            "country_of_origin": "Germany",
            "status": "Approved",
            "draft_input_data": {**clean_draft, "invoice_number": "INV-W23-200", "acid_number": "7595528271029310029"},
        },
    )
    assert clean_res.status_code == 201, clean_res.text
    assert clean_res.json()["status"] == "Approved"


def test_w23b_inspection_ilac_all_exception_gate_scenarios(client, db_session):
    _seed_base_shipment(db_session)
    officer_headers = _seed_role_headers(
        db_session,
        "officer_insp_w23b",
        "CUSTOMS_OFFICER",
        extra_perms=("import_documentation.view", "import_documentation.upload", "import_documentation.approve"),
    )
    gm_headers = _auth_headers(db_session, "gm_insp_w23b", "GENERAL_MANAGER")

    clean_insp = {
        "inspection_agency": "SGS",
        "regulatory_authority": "General Organization for Export and Import Control (GOEIC)",
        "importer_name": "Delta Industrial SAE",
        "exporter_name": "Siemens Mobility GmbH",
        "invoice_number": "INV-W23-100",
        "certificate_number": "SGS-ILAC-2026-99",
        "country_of_origin": "Germany",
        "acid_number": ACID_19,
        "standard_specification": "ES 13501-1",
    }

    # 1. Missing field (certificate_number omitted) -> 400
    miss_insp = dict(clean_insp)
    miss_insp.pop("certificate_number")
    assert client.post(
        "/api/v1/import-documentation/inspection",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "inspection_type": "COC (Certificate of Conformity)",
            "inspection_agency": "SGS",
            "status": "Verified",
            "draft_input_data": miss_insp,
        },
    ).status_code == 400

    # 2. Similar party names + override_reason only -> 400
    sim_insp = {**clean_insp, "exporter_name": "Siemens Mobility Ltd"}
    assert client.post(
        "/api/v1/import-documentation/inspection",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "inspection_type": "COC (Certificate of Conformity)",
            "inspection_agency": "SGS",
            "certificate_number": "SGS-ILAC-2026-99",
            "status": "Discrepancy_Accepted",
            "override_reason": "Plain reason without authority",
            "draft_input_data": sim_insp,
        },
    ).status_code == 400

    # 3. Officer with manager_override=True -> 403
    assert client.post(
        "/api/v1/import-documentation/inspection",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "inspection_type": "COC (Certificate of Conformity)",
            "inspection_agency": "SGS",
            "certificate_number": "SGS-ILAC-2026-99",
            "status": "Discrepancy_Accepted",
            "manager_override": True,
            "override_reason": "Officer override attempt",
            "draft_input_data": sim_insp,
        },
    ).status_code == 403

    # 4. Non-approved Correction Requested save allowed (201)
    corr = client.post(
        "/api/v1/import-documentation/inspection",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "inspection_type": "COC (Certificate of Conformity)",
            "inspection_agency": "SGS",
            "certificate_number": "SGS-ILAC-2026-99",
            "status": "Correction Requested",
            "draft_input_data": sim_insp,
        },
    )
    assert corr.status_code == 201
    insp_id = corr.json()["inspection_review_id"]

    # 5. Officer trying /inspection/{id}/material-exception -> 403; GM with short reason -> 400
    assert client.post(
        f"/api/v1/import-documentation/inspection/{insp_id}/material-exception",
        headers=officer_headers,
        json={"reason": "Officer self-exception attempt on Inspection"},
    ).status_code == 403

    assert client.post(
        f"/api/v1/import-documentation/inspection/{insp_id}/material-exception",
        headers=gm_headers,
        json={"reason": "abc"},
    ).status_code == 400

    # 6. GM with valid reason -> Discrepancy_Accepted (200) + AuditLog
    gm_ok = client.post(
        f"/api/v1/import-documentation/inspection/{insp_id}/material-exception",
        headers=gm_headers,
        json={"reason": "GM accepted ILAC exporter suffix difference"},
    )
    assert gm_ok.status_code == 200
    assert gm_ok.json()["status"] == "Discrepancy_Accepted"
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "InspectionCertificateReviewSession",
            AuditLog.entity_id == insp_id,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
        is not None
    )

    # 7. Clean inspection on fresh file passes without manager_override
    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-W23-INSP-CLEAN",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        pi_number="INV-W23-200",
        acid_number="7595528271029310029",
        hs_code="85044000",
        is_active=True,
    )
    db_session.add(imp2)
    req2 = InspectionRequest(
        request_code="INSP-W23-02",
        import_file_id=2,
        inspection_body_id=10,
        inspection_body_name="SGS",
        inspection_scope="ILAC_COC",
        status="Issued",
        is_active=True,
    )
    db_session.add(req2)
    db_session.commit()
    clean_res = client.post(
        "/api/v1/import-documentation/inspection",
        headers=officer_headers,
        json={
            "import_file_id": 2,
            "inspection_request_id": req2.request_id,
            "inspection_type": "COC (Certificate of Conformity)",
            "inspection_agency": "SGS",
            "certificate_number": "SGS-CLEAN-2",
            "status": "Verified",
            "draft_input_data": {
                "inspection_agency": "SGS",
                "regulatory_authority": "General Organization for Export and Import Control (GOEIC)",
                "importer_name": "Delta Industrial SAE",
                "exporter_name": "Siemens Mobility GmbH",
                "invoice_number": "INV-W23-200",
                "certificate_number": "SGS-CLEAN-2",
                "country_of_origin": "Germany",
                "acid_number": "7595528271029310029",
            },
        },
    )
    assert clean_res.status_code == 201, clean_res.text
    assert clean_res.json()["status"] == "Verified"


def test_w23b_invoice_bl_all_exception_gate_scenarios(client, db_session):
    _seed_base_shipment(db_session)
    officer_headers = _seed_role_headers(
        db_session,
        "officer_invbl_w23b",
        "CUSTOMS_OFFICER",
        extra_perms=("import_documentation.view", "import_documentation.upload", "import_documentation.approve"),
    )
    gm_headers = _auth_headers(db_session, "gm_invbl_w23b", "GENERAL_MANAGER")

    from modules.incoterms.model import Incoterm
    if not db_session.query(Incoterm).filter_by(incoterm_code="FOB").first():
        db_session.add(Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True))
    # Seed W1.1 SWIFT transfer of 8,000 EUR (so > 8,000 EUR triggers W1.1 SWIFT violation!)
    db_session.add(
        PaymentRequestSession(
            payment_code="PAY-W23B-01",
            title="Supplier SWIFT",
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
            swift_reference_no="SWF-W23B-01",
            is_active=True,
        )
    )
    db_session.commit()

    clean_inv = {
        "invoice_number": "INV-W23-100",
        "acid_number": ACID_19,
        "shipper": "Siemens Mobility GmbH\nAddress: Munich, Germany",
        "consignee": "Delta Industrial SAE\nAddress: 10th of Ramadan, Egypt",
        "importer_tax_id": "100200300",
        "currency": "EUR",
        "incoterm": "FOB",
        "total_amount": 8000.0,
        "total_gross_weight_kg": 5000.0,
        "qty_pkg": 10,
        "hs_code": "85044000",
    }
    clean_bl = {
        "draft_bl_number": "MEDUW23B01",
        "acid_number": ACID_19,
        "shipper": "Siemens Mobility GmbH\nAddress: Munich, Germany",
        "consignee": "Delta Industrial SAE\nAddress: 10th of Ramadan, Egypt",
        "importer_tax_id": "100200300",
        "currency": "EUR",
        "incoterm": "FOB",
        "total_amount": 8000.0,
        "total_gross_weight_kg": 5000.0,
        "qty_pkg": 10,
        "hs_code": "85044000",
    }

    # 1. Missing field (total_gross_weight_kg omitted) -> 400
    miss_inv = dict(clean_inv)
    miss_inv.pop("total_gross_weight_kg")
    assert client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={"import_file_id": 1, "is_draft": False, "invoice_data": miss_inv, "bl_data": clean_bl},
    ).status_code == 400

    # 2. Old 1.0% weight variance (within deleted 1.5% tolerance!) + plain notes -> 400
    var_inv = {**clean_inv, "total_gross_weight_kg": 5050.0}
    assert client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "is_draft": False,
            "invoice_data": var_inv,
            "bl_data": clean_bl,
            "notes": "Within 1% tolerance ok",
            "override_reason": "Plain override reason only",
        },
    ).status_code == 400

    # 3. Similar party name (Siemens Mobility Ltd) -> 400
    sim_inv = {**clean_inv, "shipper": "Siemens Mobility Ltd\nAddress: Munich, Germany"}
    assert client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={"import_file_id": 1, "is_draft": False, "invoice_data": sim_inv, "bl_data": clean_bl},
    ).status_code == 400

    # 4. W1.1 SWIFT exceeded (9000 > 8000) -> 403 when officer tries manager_override=True
    swift_over_inv = {**clean_inv, "total_amount": 9000.0}
    swift_over_bl = {**clean_bl, "total_amount": 9000.0}
    assert client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "is_draft": False,
            "invoice_data": swift_over_inv,
            "bl_data": swift_over_bl,
            "manager_override": True,
            "override_reason": "Officer override on SWIFT variance",
        },
    ).status_code == 403

    # Save draft with 1.0% variance, then test GM /material-exception route (short reason -> 400, officer -> 403, GM -> 200)
    draft_res = client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={"import_file_id": 1, "is_draft": True, "invoice_data": var_inv, "bl_data": clean_bl},
    )
    assert draft_res.status_code == 201
    sid = draft_res.json()["session_id"]

    assert client.post(
        f"/api/v1/import-documentation/invoice-bl/sessions/{sid}/material-exception",
        headers=officer_headers,
        json={"reason": "Officer self-exception attempt"},
    ).status_code == 403

    # 5. GM with short reason -> 400
    assert client.post(
        f"/api/v1/import-documentation/invoice-bl/sessions/{sid}/material-exception",
        headers=gm_headers,
        json={"reason": "bad"},
    ).status_code == 400

    # 6. GM with valid reason -> 200 certified + AuditLog written
    gm_ok = client.post(
        f"/api/v1/import-documentation/invoice-bl/sessions/{sid}/material-exception",
        headers=gm_headers,
        json={"reason": "GM accepted 50kg pallet weight rounding difference"},
    )
    assert gm_ok.status_code == 200, gm_ok.text
    assert gm_ok.json()["is_draft"] is False
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "InvoiceBLMatchSession",
            AuditLog.entity_id == sid,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
        is not None
    )

    # 7. Clean exact match without exception succeeds on fresh file 2
    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-W23-INVBL-CLEAN",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        pi_number="INV-W23-200",
        acid_number="7595528271029310029",
        hs_code="85044000",
        estimated_cost_currency="EUR",
        estimated_cost=10000.0,
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        is_active=True,
    )
    db_session.add(imp2)
    db_session.commit()
    clean_res = client.post(
        "/api/v1/import-documentation/invoice-bl/sessions",
        headers=officer_headers,
        json={
            "import_file_id": 2,
            "is_draft": False,
            "invoice_data": {**clean_inv, "acid_number": "7595528271029310029"},
            "bl_data": {**clean_bl, "acid_number": "7595528271029310029"},
        },
    )
    assert clean_res.status_code == 201
    assert clean_res.json()["overall_status"] == "FULLY_MATCHED"


def test_w23b_draft_bl_container_set_missing_and_exception_gate_scenarios(client, db_session):
    _seed_base_shipment(db_session)
    officer_headers = _seed_role_headers(
        db_session,
        "officer_bl_w23b",
        "CUSTOMS_OFFICER",
        extra_perms=("import_documentation.view", "import_documentation.upload", "import_documentation.approve"),
    )
    broker_headers = _seed_role_headers(
        db_session,
        "broker_bl_w23b",
        "CUSTOMS_BROKER",
        extra_perms=("import_documentation.view", "import_documentation.upload", "import_documentation.approve"),
    )
    gm_headers = _auth_headers(db_session, "gm_bl_w23b", "GENERAL_MANAGER")

    # 1. Missing field (acid_number missing) enters open_discrepancies_count and sets REVISION_REQUIRED
    miss_cmp = client.post(
        "/api/v1/import-documentation/draft-bl/compare",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "draft_fields": {
                "shipper": "Siemens Mobility GmbH",
                "consignee": "Delta Industrial SAE",
                "notify_party": "Delta Industrial SAE",
            },
        },
    )
    assert miss_cmp.status_code == 200
    assert miss_cmp.json()["open_discrepancies_count"] >= 1
    assert miss_cmp.json()["status"] == "REVISION_REQUIRED"

    # 2. Container set out-of-order matches while different party suffix fails exact equality
    rev_res = client.post(
        "/api/v1/import-documentation/draft-bl",
        headers=officer_headers,
        json={
            "import_file_id": 1,
            "draft_bl_number": "MEDUBLW23B1",
            "is_draft": False,
            "draft_input_data": {
                "shipper": "Siemens Mobility Ltd",  # similar party suffix -> must count as discrepancy
                "consignee": "Delta Industrial SAE",
                "notify_party": "Delta Industrial SAE",
                "acid_number": ACID_19,
                "pol": "Hamburg",
                "pod": "El Dekheila Port (non TMT)",
                "total_gross_weight_kg": 5000.0,
                "qty_pkg": 100,
            },
        },
    )
    assert rev_res.status_code == 201
    rev_id = rev_res.json()["bl_review_id"]
    assert rev_res.json()["status"] == "REVISION_REQUIRED"
    assert rev_res.json()["open_discrepancies_count"] >= 1

    # 3. Dual approval without manager_override -> 400
    assert client.post(
        "/api/v1/import-documentation/draft-bl/dual-approval",
        headers=officer_headers,
        json={"bl_review_id": rev_id, "role": "importer", "action": "Approved", "override_reason": "Plain reason only"},
    ).status_code == 400

    # 4. Officer trying manager_override=True -> 403
    assert client.post(
        "/api/v1/import-documentation/draft-bl/dual-approval",
        headers=officer_headers,
        json={"bl_review_id": rev_id, "role": "importer", "action": "Approved", "manager_override": True, "override_reason": "Officer self-override"},
    ).status_code == 403

    # 5. GM with short reason -> 400
    assert client.post(
        "/api/v1/import-documentation/draft-bl/dual-approval",
        headers=gm_headers,
        json={"bl_review_id": rev_id, "role": "importer", "action": "Approved", "manager_override": True, "override_reason": "no"},
    ).status_code == 400

    # 6. GM approves importer role with manager_override=True + valid reason -> succeeds + AuditLog
    gm_step = client.post(
        "/api/v1/import-documentation/draft-bl/dual-approval",
        headers=gm_headers,
        json={
            "bl_review_id": rev_id,
            "role": "importer",
            "action": "Approved",
            "manager_override": True,
            "override_reason": "GM accepted shipper legal suffix variance on Draft B/L",
        },
    )
    assert gm_step.status_code == 200
    assert gm_step.json()["importer_approval_status"] == "Approved"
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "DraftBLReviewSession",
            AuditLog.entity_id == rev_id,
            AuditLog.action == "MATERIAL_EXCEPTION_APPROVED",
        )
        .first()
        is not None
    )

    # Complete missing broker role: /approve by officer WITHOUT manager_override still fails (400); GM completes it
    assert client.post(
        f"/api/v1/import-documentation/draft-bl/{rev_id}/approve",
        headers=broker_headers,
        json={"manager_override": False},
    ).status_code == 400

    gm2_headers = _auth_headers(db_session, "gm2_bl_w23b", "GENERAL_MANAGER")
    final_res = client.post(
        f"/api/v1/import-documentation/draft-bl/{rev_id}/approve",
        headers=gm2_headers,
        json={"manager_override": True, "override_reason": "Second GM signed off broker completion"},
    )
    assert final_res.status_code == 200
    assert final_res.json()["status"] == "FINAL"

    # 7. Clean Draft B/L with matching container set (different order!) passes WITHOUT manager_override
    from modules.cargo_shipping.model import CargoShippingRecord
    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-W23-BL-CLEAN",
        company_id=1,
        company_name="Delta Industrial SAE",
        supplier_id=1,
        supplier_name="Siemens Mobility GmbH",
        acid_number="7595528271029310029",
        port_of_loading="Hamburg",
        port_of_discharge="El Dekheila Port (non TMT)",
        is_active=True,
    )
    db_session.add(imp2)
    db_session.flush()
    db_session.add(
        CargoShippingRecord(
            cargo_shipping_code="CS-W23B-2",
            import_file_id=2,
            is_active=True,
            containers_loading_data=[
                {"container_no": "MSCU1111111", "seal_no": "S1", "container_type": "40HC"},
                {"container_no": "MSCU2222222", "seal_no": "S2", "container_type": "40HC"},
            ],
        )
    )
    db_session.commit()

    clean_bl = client.post(
        "/api/v1/import-documentation/draft-bl",
        headers=officer_headers,
        json={
            "import_file_id": 2,
            "draft_bl_number": "MEDUCLEAN2",
            "is_draft": False,
            "draft_input_data": {
                "shipper": "Siemens Mobility GmbH\nAddress: Munich, Germany",
                "consignee": "Delta Industrial SAE\nAddress: 10th of Ramadan, Egypt",
                "notify_party": "Delta Industrial SAE\nAddress: 10th of Ramadan, Egypt",
                "importer_tax_id": "100200300",
                "acid_number": "7595528271029310029",
                "container_summary": "MSCU2222222 / Seal: S2; MSCU1111111 / Seal: S1",
            },
        },
    )
    assert clean_bl.status_code == 201, clean_bl.text
    assert clean_bl.json()["status"] == "REVIEWED_PENDING_APPROVAL", clean_bl.json()
    clean_id = clean_bl.json()["bl_review_id"]
    assert client.post(
        "/api/v1/import-documentation/draft-bl/dual-approval",
        headers=officer_headers,
        json={"bl_review_id": clean_id, "role": "importer", "action": "Approved"},
    ).status_code == 200
    done_bl = client.post(
        f"/api/v1/import-documentation/draft-bl/{clean_id}/approve",
        headers=broker_headers,
    )
    assert done_bl.status_code == 200
    assert done_bl.json()["status"] == "FINAL"
