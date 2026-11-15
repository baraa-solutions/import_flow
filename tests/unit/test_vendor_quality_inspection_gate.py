"""
Unit Tests for Smart Inspection Decision Gate & Customs Precedents
"""

from datetime import datetime, timezone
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
