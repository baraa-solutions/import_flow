"""
Unit Tests for Smart Inspection Decision Gate & Customs Precedents
"""

from datetime import date, datetime, timedelta, timezone
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.regulatory_matrix.model import HsCodeRegulatoryRequirement
from modules.suppliers.model import Supplier
from modules.vendor_quality.model import VendorQualityAndPSI
from modules.vendor_quality.schemas import (
    ApplyInspectionDecisionRequest,
    InspectionGateEvaluateRequest,
    InspectionGateItemInput,
)
from modules.vendor_quality.service import VendorQualityService


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


def test_gate_exempt_non_regulated(db_session):
    service = VendorQualityService(db_session)

    # Supplier not registered, but HS code is non-regulated (e.g. 0501.00 - human hair)
    supplier = Supplier(
        company_name="Raw Materials Co",
        supplier_code="SUP-RAW-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-RAW-001",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Stuttgart Industrial Zone, Germany",
        registered_decree_43=False,
        white_list_registered=False,
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        hs_code="0501.00.00",
    )
    result = service.evaluate_inspection_gate(req)

    assert result.decision == "EXEMPT_NON_REGULATED"
    assert result.decision_badge == "EXEMPT"
    assert result.action == "AUTO_SKIP"
    assert result.requires_psi_regulatory is False


def test_gate_exempt_decree_43_or_white_list(db_session):
    service = VendorQualityService(db_session)

    # Supplier registered under Decree 43, HS code is plastics (3907)
    supplier = Supplier(
        company_name="Shanghai Plastics Ltd",
        supplier_code="SUP-PLAST-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-SH-001",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai Free Trade Zone, China",
        registered_decree_43=True,
        white_list_registered=True,
        has_iso_9001=True,
        iso_9001_number="ISO-9001-2026-SH",
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        hs_code="3907.61.00.00",
    )
    result = service.evaluate_inspection_gate(req)

    assert result.decision == "EXEMPT_WHITE_LIST"
    assert result.decision_badge == "WHITE_LIST"
    assert result.action == "ALLOW_MANUFACTURER_CERT"
    assert result.is_decree_43 is True
    assert result.is_white_list is True
    assert result.has_iso is True


def test_gate_valid_precedent_exists(db_session):
    service = VendorQualityService(db_session)

    # Supplier NOT Decree 43, HS code is 3907 (regulated), but has prior released shipment
    supplier = Supplier(
        company_name="Zhejiang Polymer Chemical",
        supplier_code="SUP-POLY-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-POLY-001",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Zhejiang Chemical Park, China",
        registered_decree_43=False,
        white_list_registered=False,
    )
    db_session.add(supplier)
    db_session.commit()

    # Prior import file and customs clearance with Declaration 46
    prev_file = ImportFile(
        import_file_code="IMP-2025-0088",
        company_name="Egyptian Plastics Corp",
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        hs_code="3907.61.00",
    )
    db_session.add(prev_file)
    db_session.commit()

    cc = CustomsClearanceRecord(
        clearance_code="CLR-2025-0088",
        import_file_id=prev_file.import_file_id,
        declaration_46_no="DEC-46-2025-9988",
        declaration_46_date=datetime(2025, 11, 15, tzinfo=timezone.utc),
        inspection_type="SGS",
        goeic_certificate_no="GOEIC-EGY-7766",
        sample_test_status="Approved",
        is_sample_drawn=True,
    )
    db_session.add(cc)
    db_session.commit()

    # Evaluate new file for same supplier & HS code
    curr_file = ImportFile(
        import_file_code="IMP-2026-0001",
        company_name="Egyptian Plastics Corp",
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        hs_code="3907.61.00",
    )
    db_session.add(curr_file)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        import_file_id=curr_file.import_file_id,
    )
    result = service.evaluate_inspection_gate(req)

    assert result.decision == "VALID_PRECEDENT_EXISTS"
    assert result.decision_badge == "PRECEDENT"
    assert result.action == "AUTO_PASS_WITH_REF"
    assert result.precedent_found is True
    assert result.precedents_count >= 1
    assert result.precedent_details.declaration_46_no == "DEC-46-2025-9988"


def test_gate_mandatory_psi(db_session):
    service = VendorQualityService(db_session)

    # Supplier NOT Decree 43, regulated HS code, NO precedents
    supplier = Supplier(
        company_name="New Unknown Toy Factory",
        supplier_code="SUP-TOY-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-TOY-001",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Zhejiang Chemical Park, China",
        registered_decree_43=False,
        white_list_registered=False,
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        hs_code="9503.00.00",  # Regulated toys
    )
    result = service.evaluate_inspection_gate(req)

    assert result.decision == "MANDATORY_PSI"
    assert result.decision_badge == "MANDATORY"
    assert result.action == "REQUIRE_PSI_CERTIFICATE"
    assert result.precedent_found is False


def test_apply_inspection_decision_lifecycle_sync(db_session):
    service = VendorQualityService(db_session)

    # Create active ImportFile currently at Phase 3 / STEP_08_COC
    imp = ImportFile(
        import_file_code="IMP-2026-0050",
        company_name="Delta Electric Imports",
        supplier_name="Ningbo Electric Ltd",
        current_step_code="STEP_08_COC",
        progress_percent=55.0,
        skipped_stages=[],
    )
    db_session.add(imp)
    db_session.commit()

    req = ApplyInspectionDecisionRequest(
        import_file_id=imp.import_file_id,
        decision="EXEMPT_WHITE_LIST",
        action="ALLOW_MANUFACTURER_CERT",
        notes="Exemption applied via Smart Gate",
    )

    resp = service.apply_inspection_decision(req, current_user_id=1)

    assert resp.success is True
    assert resp.psi_result == "WAIVED"
    assert resp.stage_updated is True

    # Verify import file was updated
    db_session.refresh(imp)
    assert "STEP_08_COC" in imp.skipped_stages
    assert imp.current_step_code != "STEP_08_COC"  # Advanced to next unskipped step (e.g. STEP_09)
    assert "[PSI Gate]" in (imp.notes or "")

    # Verify VendorQualityAndPSI record was created
    record = (
        db_session.query(VendorQualityAndPSI)
        .filter(VendorQualityAndPSI.import_file_id == imp.import_file_id)
        .first()
    )
    assert record is not None
    assert record.psi_result == "WAIVED"
    assert record.inspection_agency == "GOEIC_EXEMPTION"
    assert record.overall_vendor_rating == 100.0


def test_gate_whitelist_item_inside_scope(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Haier White List Group",
        supplier_code="SUP-WL-IN-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-WL-IN-01",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Qingdao, China",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=180),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=180),
        has_iso=True,
        iso_expiry=today + timedelta(days=180),
        white_list_registered_industries=json.dumps([
            {
                "factory": "Qingdao Cooling Plant",
                "country": "China",
                "industry": "Home Appliances",
                "hs_codes": ["8418.10"],
            }
        ]),
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="Qingdao Cooling Plant",
                country_of_origin="China",
                industry="Home Appliances",
            )
        ],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)

    assert result.decision == "EXEMPT_WHITE_LIST"
    assert result.action == "ALLOW_MANUFACTURER_CERT"
    assert result.requires_ilac is False
    assert len(result.item_decisions) == 1
    assert result.item_decisions[0].scope_status == "IN_SCOPE"
    assert result.item_decisions[0].requires_ilac is False


def test_gate_whitelist_item_outside_scope_requires_ilac_per_item(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Multi-Line Exporter",
        supplier_code="SUP-WL-OUT-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-WL-OUT-01",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shenzhen, China",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=180),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=180),
        has_iso=True,
        iso_expiry=today + timedelta(days=180),
        white_list_registered_industries=json.dumps([
            {
                "factory": "Approved Fridge Factory",
                "country": "China",
                "industry": "Appliances",
                "hs_codes": ["8418"],
            }
        ]),
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="Approved Fridge Factory",
                country_of_origin="China",
            ),
            InspectionGateItemInput(
                hs_code="9503.00.00",
                factory_name="Approved Fridge Factory",
                country_of_origin="China",
            ),
            InspectionGateItemInput(
                hs_code="8418.21.00",
                factory_name="Unregistered Sub-Factory",
                country_of_origin="China",
            ),
        ],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)

    assert result.decision == "MANDATORY_PSI"
    assert result.action == "REQUIRE_PSI_CERTIFICATE"
    assert result.requires_ilac is True
    assert len(result.item_decisions) == 3

    in_scope, bad_hs, bad_factory = result.item_decisions
    assert in_scope.scope_status == "IN_SCOPE"
    assert in_scope.requires_ilac is False
    assert bad_hs.scope_status == "OUT_OF_SCOPE_HS"
    assert bad_hs.requires_ilac is True
    assert "9503.00.00" in bad_hs.reason_en
    assert bad_factory.scope_status == "OUT_OF_SCOPE_FACTORY"
    assert bad_factory.requires_ilac is True
    assert "Unregistered Sub-Factory" in bad_factory.reason_en


def test_gate_supplier_not_on_whitelist(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Decree 43 Only Supplier",
        supplier_code="SUP-NO-WL-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-NO-WL-01",
        foreign_exporter_country="Turkey",
        foreign_exporter_country_code="TR",
        address="Istanbul, Turkey",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=120),
        white_list_registered=False,
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[InspectionGateItemInput(hs_code="8418.10.00")],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)

    assert result.decision == "MANDATORY_PSI"
    assert result.requires_ilac is True
    assert result.item_decisions[0].scope_status == "NOT_WHITELISTED"
    assert result.item_decisions[0].requires_ilac is True


def test_gate_missing_decree_43_blocks_whitelist_exemption(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Missing Decree 43 Supplier",
        supplier_code="SUP-NO-D43-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-NO-D43-01",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan, Italy",
        registered_decree_43=False,
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=120),
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[InspectionGateItemInput(hs_code="8418.10.00")],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)

    assert result.decision == "MANDATORY_PSI"
    assert result.is_decree_43 is False
    assert result.requires_ilac is True
    assert result.item_decisions[0].scope_status == "MISSING_DECREE_43"
    assert result.item_decisions[0].requires_ilac is True


def test_gate_expired_iso_denies_whitelist_exemption(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Expired ISO Supplier",
        supplier_code="SUP-EXP-ISO-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-EXP-ISO-01",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich, Germany",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=120),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=120),
        has_iso=True,
        iso_expiry=today - timedelta(days=5),
        white_list_registered_industries=json.dumps([
            {"factory": "Munich Plant", "country": "Germany", "hs_codes": ["8418"]}
        ]),
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="Munich Plant",
                country_of_origin="Germany",
            )
        ],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)

    assert result.decision == "MANDATORY_PSI"
    assert result.is_iso_valid is False
    assert result.iso_status == "EXPIRED"
    assert result.requires_ilac is True
    assert result.item_decisions[0].scope_status == "EXPIRED_ISO"
    assert result.item_decisions[0].requires_ilac is True


def test_gate_whitelist_arabic_industry_normalization_and_storage_preserved(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    stored_factory = "مصنع الأمل الذهبي ١"
    stored_industry = "أجهزة كهربائية منزلية كبرى"
    supplier = Supplier(
        company_name="Arabic White List Supplier",
        supplier_code="SUP-WL-AR-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-WL-AR-01",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Guangzhou, China",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=180),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=180),
        has_iso=True,
        iso_expiry=today + timedelta(days=180),
        white_list_registered_industries=json.dumps([
            {
                "factory": stored_factory,
                "country": "China",
                "industry": stored_industry,
                "hs_codes": ["8418.10"],
            }
        ], ensure_ascii=False),
    )
    db_session.add(supplier)
    db_session.commit()
    db_session.refresh(supplier)

    # Stored text must stay as entered by the user (matching-only normalization)
    assert supplier.parsed_white_list_registered_industries[0]["factory"] == stored_factory
    assert supplier.parsed_white_list_registered_industries[0]["industry"] == stored_industry

    # 1. Variant Arabic letters, tashkeel, tatweel, NBSP/ZWSP, Arabic/Western digits -> IN_SCOPE
    ok_req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="مَصْنَعُ\u00A0الاملِ\u200Bالذهبـي 1",
                country_of_origin="China",
                industry="اجهزه\u00A0كهربائيه\u200Bمنزليه كبري",
            )
        ],
    )
    ok_res = service.evaluate_inspection_gate(ok_req, reference_date=today)
    assert ok_res.decision == "EXEMPT_WHITE_LIST"
    assert ok_res.requires_ilac is False
    assert ok_res.item_decisions[0].scope_status == "IN_SCOPE"

    # 2. Misleadingly similar industry must NOT match -> MANDATORY_PSI / requires_ilac=True
    bad_req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="مصنع الأمل الذهبي ١",
                country_of_origin="China",
                industry="أجهزة إلكترونية منزلية كبرى",
            )
        ],
    )
    bad_res = service.evaluate_inspection_gate(bad_req, reference_date=today)
    assert bad_res.decision == "MANDATORY_PSI"
    assert bad_res.requires_ilac is True
    assert bad_res.item_decisions[0].scope_status == "OUT_OF_SCOPE_FACTORY"


def test_gate_whitelist_legacy_unrestricted_preserved(db_session):
    service = VendorQualityService(db_session)
    today = date(2026, 6, 1)

    supplier = Supplier(
        company_name="Legacy Unrestricted Supplier",
        supplier_code="SUP-WL-LEG-01",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id="EXP-WL-LEG-01",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Ningbo, China",
        registered_decree_43=True,
        decree_43_expiry=today + timedelta(days=180),
        white_list_registered=True,
        white_list_expiry=today + timedelta(days=180),
        has_iso=True,
        iso_expiry=today + timedelta(days=180),
        white_list_registered_industries=None,
    )
    db_session.add(supplier)
    db_session.commit()

    req = InspectionGateEvaluateRequest(
        vendor_id=supplier.supplier_id,
        items=[
            InspectionGateItemInput(
                hs_code="8418.10.00",
                factory_name="أي مصنع",
                country_of_origin="China",
                industry="أجهزة كهربائية",
            )
        ],
    )
    result = service.evaluate_inspection_gate(req, reference_date=today)
    assert result.decision == "EXEMPT_WHITE_LIST"
    assert result.requires_ilac is False
    assert result.item_decisions[0].scope_status == "LEGACY_UNRESTRICTED"
