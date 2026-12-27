"""
Unit and API-level tests for Import Files Multi-PO consistency validation.
Business Rule: One shipment (Import File) can contain multiple POs ONLY IF
the exporter (supplier) and the importer (company) are identical across all
of those POs, matching the Import File header.
"""

import pytest
from datetime import date
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.projects.model import Project
from modules.incoterms.model import Incoterm
from modules.currencies.model import Currency
from modules.purchase_orders.model import PurchaseOrder, POLineItem, POShipmentAllocation
from modules.import_files.model import ImportFile
from modules.import_files.schemas import ImportFileCreate, ImportFileUpdate
from modules.import_files.validators import (
    validate_pos_exporter_importer_consistency,
    check_po_fully_allocated_to_other_file,
)
import modules.import_files.service as service


@pytest.fixture
def db_session():
    """Isolated in-memory SQLite DB fixture."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()

    # Seed 2 companies
    comp1 = ImportCompany(
        company_id=1,
        importer_name="Al-Ahram Import Co",
        vat_id="111-222-333",
        registration_number="REG-01",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-001",
        importer_id_expiry=date(2028, 1, 1),
        vat_id_expiry=date(2028, 1, 1),
        registration_expiry=date(2028, 1, 1),
        is_active=True,
    )
    comp2 = ImportCompany(
        company_id=2,
        importer_name="Delta Trading Corp",
        vat_id="444-555-666",
        registration_number="REG-02",
        address="Alexandria",
        country="Egypt",
        importer_id="IMP-002",
        importer_id_expiry=date(2028, 1, 1),
        vat_id_expiry=date(2028, 1, 1),
        registration_expiry=date(2028, 1, 1),
        is_active=True,
    )

    # Seed 2 suppliers
    sup1 = Supplier(
        supplier_id=1,
        supplier_code="SUP-01",
        company_name="Siemens AG",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="DE-01",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    sup2 = Supplier(
        supplier_id=2,
        supplier_code="SUP-02",
        company_name="Schneider Electric",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="FR-01",
        foreign_exporter_country="France",
        foreign_exporter_country_code="FR",
        address="Paris",
        is_active=True,
    )

    inco = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    curr = Currency(currency_id=1, currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    proj = Project(
        project_id=1,
        project_code="PRJ-01",
        project_name="Turbine Expansion",
        project_owner="Kamal",
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        is_active=True,
    )

    db.add_all([comp1, comp2, sup1, sup2, inco, curr, proj])
    db.commit()

    # Seed POs
    # PO 1: Company 1, Supplier 1
    po1 = PurchaseOrder(
        po_id=101,
        po_number="PO-2026-101",
        proforma_invoice_number="PI-101",
        company_id=1,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("10000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )
    po1_item = POLineItem(
        item_id=1,
        po_id=101,
        description_ar="توربين بخاري 1",
        quantity=Decimal("10.0"),
        unit_of_measure="PCS",
        unit_price=Decimal("1000.0"),
        total_price=Decimal("10000.0"),
    )

    # PO 2: Company 1, Supplier 1 (same exporter & importer)
    po2 = PurchaseOrder(
        po_id=102,
        po_number="PO-2026-102",
        proforma_invoice_number="PI-102",
        company_id=1,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("5000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )
    po2_item = POLineItem(
        item_id=2,
        po_id=102,
        description_ar="قطع غيار توربين",
        quantity=Decimal("5.0"),
        unit_of_measure="PCS",
        unit_price=Decimal("1000.0"),
        total_price=Decimal("5000.0"),
    )

    # PO 3: Company 1, Supplier 2 (different supplier!)
    po3 = PurchaseOrder(
        po_id=103,
        po_number="PO-2026-103",
        proforma_invoice_number="PI-103",
        company_id=1,
        supplier_id=2,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("8000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )

    # PO 4: Company 2, Supplier 1 (different company!)
    po4 = PurchaseOrder(
        po_id=104,
        po_number="PO-2026-104",
        proforma_invoice_number="PI-104",
        company_id=2,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=Decimal("7000.00"),
        fulfillment_status="OPEN",
        is_active=True,
    )

    db.add_all([po1, po1_item, po2, po2_item, po3, po4])
    db.commit()

    try:
        yield db
    finally:
        db.close()


class TestMultiPoValidatorUnit:
    """Test suite for validate_pos_exporter_importer_consistency."""

    def test_empty_list_and_none(self, db_session):
        """Empty or None po_ids should pass without error."""
        eff_c, eff_s, pos = validate_pos_exporter_importer_consistency(
            db_session, [], company_id=1, supplier_id=1
        )
        assert eff_c == 1
        assert eff_s == 1
        assert pos == []

        eff_c2, eff_s2, pos2 = validate_pos_exporter_importer_consistency(
            db_session, None, company_id=1, supplier_id=1
        )
        assert eff_c2 == 1
        assert eff_s2 == 1
        assert pos2 == []

    def test_valid_case_same_exporter_and_importer(self, db_session):
        """Valid case: both POs have company_id=1 and supplier_id=1."""
        eff_c, eff_s, pos = validate_pos_exporter_importer_consistency(
            db_session, [101, 102], company_id=1, supplier_id=1
        )
        assert eff_c == 1
        assert eff_s == 1
        assert len(pos) == 2
        assert [p.po_id for p in pos] == [101, 102]

    def test_inherit_company_and_supplier_when_unset(self, db_session):
        """If company_id and supplier_id are None, inherit from the first PO."""
        eff_c, eff_s, pos = validate_pos_exporter_importer_consistency(
            db_session, [101, 102], company_id=None, supplier_id=None
        )
        assert eff_c == 1
        assert eff_s == 1
        assert len(pos) == 2

    def test_wrong_supplier_rejection(self, db_session):
        """PO 103 has supplier_id=2 while header / PO 101 has supplier_id=1."""
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [101, 103], company_id=1, supplier_id=1
            )
        assert exc_info.value.status_code == 400
        detail = exc_info.value.detail
        assert detail["code"] == "PO_CONSISTENCY_ERROR"
        reasons = [e["reason"] for e in detail["errors"]]
        assert "WRONG_SUPPLIER" in reasons
        wrong_sup_err = next(e for e in detail["errors"] if e["reason"] == "WRONG_SUPPLIER")
        assert wrong_sup_err["po_id"] == 103

    def test_wrong_company_rejection(self, db_session):
        """PO 104 has company_id=2 while header / PO 101 has company_id=1."""
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [101, 104], company_id=1, supplier_id=1
            )
        assert exc_info.value.status_code == 400
        detail = exc_info.value.detail
        assert detail["code"] == "PO_CONSISTENCY_ERROR"
        reasons = [e["reason"] for e in detail["errors"]]
        assert "WRONG_COMPANY" in reasons
        wrong_comp_err = next(e for e in detail["errors"] if e["reason"] == "WRONG_COMPANY")
        assert wrong_comp_err["po_id"] == 104

    def test_duplicate_po_rejection(self, db_session):
        """Duplicate PO IDs in po_ids list must be rejected."""
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [101, 102, 101], company_id=1, supplier_id=1
            )
        assert exc_info.value.status_code == 400
        detail = exc_info.value.detail
        assert detail["code"] == "PO_CONSISTENCY_ERROR"
        reasons = [e["reason"] for e in detail["errors"]]
        assert "DUPLICATE" in reasons
        dup_err = next(e for e in detail["errors"] if e["reason"] == "DUPLICATE")
        assert dup_err["po_id"] == 101

    def test_not_found_po_rejection(self, db_session):
        """Non-existent PO ID must be rejected with NOT_FOUND."""
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [101, 999999], company_id=1, supplier_id=1
            )
        assert exc_info.value.status_code == 400
        detail = exc_info.value.detail
        assert detail["code"] == "PO_CONSISTENCY_ERROR"
        reasons = [e["reason"] for e in detail["errors"]]
        assert "NOT_FOUND" in reasons
        nf_err = next(e for e in detail["errors"] if e["reason"] == "NOT_FOUND")
        assert nf_err["po_id"] == 999999

    def test_fully_allocated_po_via_direct_link(self, db_session):
        """PO linked to another active import file without partial allocations is rejected."""
        other_file = ImportFile(
            import_file_id=50,
            import_file_code="IMP-2026-0050",
            custom_file_number="FILE-50",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            is_active=True,
        )
        db_session.add(other_file)
        db_session.commit()

        # Link PO 102 directly to other_file
        po2 = db_session.get(PurchaseOrder, 102)
        po2.import_file_id = 50
        db_session.commit()

        # Try to link PO 102 to a new file (current_file_id=None or 51)
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [102], company_id=1, supplier_id=1, current_file_id=51
            )
        assert exc_info.value.status_code == 400
        detail = exc_info.value.detail
        reasons = [e["reason"] for e in detail["errors"]]
        assert "FULLY_ALLOCATED" in reasons

        # But updating file 50 itself should be allowed
        eff_c, eff_s, pos = validate_pos_exporter_importer_consistency(
            db_session, [102], company_id=1, supplier_id=1, current_file_id=50
        )
        assert len(pos) == 1

    def test_fully_allocated_po_via_shipped_quantity(self, db_session):
        """PO whose line items are 100% allocated to other files is rejected."""
        other_file = ImportFile(
            import_file_id=60,
            import_file_code="IMP-2026-0060",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            is_active=True,
        )
        db_session.add(other_file)
        db_session.commit()

        # PO 101 has 10 units ordered. Allocate 10 units to other_file (60)
        alloc = POShipmentAllocation(
            po_id=101,
            po_line_item_id=1,
            import_file_id=60,
            allocated_quantity=10.0,
            shipped_quantity=10.0,
            status="In Transit",
        )
        db_session.add(alloc)
        db_session.commit()

        # Validating for a new file should fail with FULLY_ALLOCATED
        with pytest.raises(HTTPException) as exc_info:
            validate_pos_exporter_importer_consistency(
                db_session, [101], company_id=1, supplier_id=1, current_file_id=70
            )
        assert exc_info.value.status_code == 400
        reasons = [e["reason"] for e in exc_info.value.detail["errors"]]
        assert "FULLY_ALLOCATED" in reasons

    def test_partially_allocated_po_remains_available(self, db_session):
        """PO with remaining balance (only 4 of 10 units allocated to another file) is allowed."""
        alloc = POShipmentAllocation(
            po_id=101,
            po_line_item_id=1,
            import_file_id=60,
            allocated_quantity=4.0,
            shipped_quantity=4.0,
            status="In Transit",
        )
        db_session.add(alloc)
        db_session.commit()

        # PO has 6 units remaining: valid for file 70!
        eff_c, eff_s, pos = validate_pos_exporter_importer_consistency(
            db_session, [101], company_id=1, supplier_id=1, current_file_id=70
        )
        assert len(pos) == 1
        assert pos[0].po_id == 101


class TestMultiPoImportFileServicesAPI:
    """API-level tests for create_import_file_service and update_import_file_service."""

    def test_create_import_file_with_valid_multiple_pos(self, db_session):
        """Creating an import file with multiple valid POs succeeds and auto-populates numbers."""
        payload = ImportFileCreate(
            custom_file_number="6701068200",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101, 102],
            shipment_mode="Sea FCL",
            project_ids=[1],
        )
        created = service.create_import_file_service(db_session, payload, current_user="TestUser")
        assert created.import_file_id is not None
        assert created.po_ids == [101, 102]
        assert "PO-2026-101" in created.po_number
        assert "PO-2026-102" in created.po_number
        assert "PI-101" in created.pi_number
        assert "PI-102" in created.pi_number

    def test_create_import_file_inherits_exporter_and_importer(self, db_session):
        """Creating an import file without explicit supplier/company inherits from the first PO."""
        payload = ImportFileCreate(
            custom_file_number="6701068201",
            company_id=None,
            company_name="Auto",
            supplier_id=None,
            supplier_name="Auto",
            po_ids=[101, 102],
            shipment_mode="Sea FCL",
        )
        created = service.create_import_file_service(db_session, payload, current_user="TestUser")
        assert created.company_id == 1
        assert created.supplier_id == 1
        assert created.company_name == "Al-Ahram Import Co"
        assert created.supplier_name == "Siemens AG"

    def test_create_import_file_rejects_inconsistent_supplier(self, db_session):
        """Creating an import file with mismatched supplier PO fails."""
        payload = ImportFileCreate(
            custom_file_number="6701068202",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101, 103],  # 103 is Schneider Electric
            shipment_mode="Sea FCL",
        )
        with pytest.raises(HTTPException) as exc_info:
            service.create_import_file_service(db_session, payload, current_user="TestUser")
        assert exc_info.value.status_code == 400
        assert exc_info.value.detail["code"] == "PO_CONSISTENCY_ERROR"

    def test_update_import_file_rejects_inconsistent_po_ids(self, db_session):
        """Updating po_ids on an existing import file rejects inconsistent POs."""
        payload = ImportFileCreate(
            custom_file_number="6701068203",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101],
            shipment_mode="Sea FCL",
        )
        created = service.create_import_file_service(db_session, payload, current_user="TestUser")

        # Try updating to add PO 104 (Delta Trading / Company 2)
        update_payload = ImportFileUpdate(po_ids=[101, 104], version=created.version)
        with pytest.raises(HTTPException) as exc_info:
            service.update_import_file_service(db_session, created.import_file_id, update_payload)
        assert exc_info.value.status_code == 400
        assert exc_info.value.detail["code"] == "PO_CONSISTENCY_ERROR"

    def test_update_import_file_rejects_supplier_change_under_existing_pos(self, db_session):
        """Changing supplier_id on an import file with linked POs belonging to the old supplier fails."""
        payload = ImportFileCreate(
            custom_file_number="6701068204",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101],
            shipment_mode="Sea FCL",
        )
        created = service.create_import_file_service(db_session, payload, current_user="TestUser")

        # Try changing supplier to 2 without clearing po_ids
        update_payload = ImportFileUpdate(supplier_id=2, supplier_name="Schneider Electric", version=created.version)
        with pytest.raises(HTTPException) as exc_info:
            service.update_import_file_service(db_session, created.import_file_id, update_payload)
        assert exc_info.value.status_code == 400
        assert exc_info.value.detail["code"] == "PO_CONSISTENCY_ERROR"

    def test_audit_consistency_service_detects_violations_read_only(self, db_session):
        """Read-only audit detects files that violate multi-PO consistency without modifying them."""
        # Insert a violating file directly into DB
        violating = ImportFile(
            import_file_id=88,
            import_file_code="IMP-2026-0088",
            custom_file_number="FILE-88",
            company_id=1,
            company_name="Al-Ahram Import Co",
            supplier_id=1,
            supplier_name="Siemens AG",
            po_ids=[101, 103],  # 103 has supplier_id=2
            is_active=True,
        )
        db_session.add(violating)
        db_session.commit()

        report = service.audit_import_files_po_consistency(db_session)
        assert report["violating_files_count"] == 1
        v = report["violations"][0]
        assert v["import_file_id"] == 88
        reasons = [iss["reason"] for iss in v["issues"]]
        assert "WRONG_SUPPLIER" in reasons

        # Verify nothing was deleted or changed
        persisted = db_session.get(ImportFile, 88)
        assert persisted is not None
        assert persisted.po_ids == [101, 103]

    def test_get_eligible_purchase_orders(self, db_session):
        """get_eligible_purchase_orders returns only eligible POs matching filters."""
        # Filter for company 1, supplier 1
        pos = service.get_eligible_purchase_orders_service(db_session, company_id=1, supplier_id=1)
        po_ids = [p["po_id"] for p in pos]
        assert 101 in po_ids
        assert 102 in po_ids
        assert 103 not in po_ids
        assert 104 not in po_ids
