import unittest
from datetime import datetime, date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.currencies.model import Currency
from modules.customs_tariff.model import CustomsTariff
from modules.external_service_providers.model import ExternalServiceProvider
from modules.transport_locations.model import TransportLocation
from modules.freight_quotations.model import FreightRFQRequest
from modules.purchase_orders.model import PurchaseOrder
from modules.freight_booking.model import ShipmentBooking
from modules.import_files.model import ImportFile
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.warehouse_receiving.schemas import (
    WarehouseReceivingCreate,
    GrnItemSchema,
    WarehouseReceivingUpdate,
    DiscrepancyReportSubmit,
)
from modules.warehouse_receiving.service import (
    create_warehouse_receiving_service,
    get_warehouse_receiving_service,
    list_warehouse_receivings_service,
    update_warehouse_receiving_service,
    report_receiving_discrepancy_service,
    soft_delete_warehouse_receiving_service,
    restore_warehouse_receiving_service,
)
from modules.warehouse_receiving.validators import validate_seal_integrity, validate_discrepancy_claim
from fastapi import HTTPException

class TestWarehouseReceivingModule(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = TestingSessionLocal()

        company = ImportCompany(
            company_id=1,
            importer_name="Gamma Import Ltd",
            vat_id="111-222-333",
            registration_number="54321",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id="IMP-003",
            importer_id_expiry=date(2028, 1, 1),
            vat_id_expiry=date(2028, 1, 1),
            registration_expiry=date(2028, 1, 1),
        )
        self.db.add(company)
        self.db.commit()

        imp_file = ImportFile(
            import_file_code="IMP-FILE-2026-0003",
            company_id=company.company_id,
            company_name=company.importer_name,
            supplier_name="Global Tech Inc",
            po_number="PO-2026-100",
            is_customs_released=True,
        )
        self.db.add(imp_file)
        self.db.commit()
        self.db.refresh(imp_file)
        self.import_file_id = imp_file.import_file_id

    def tearDown(self):
        self.db.close()

    def _create_valid_grn(self):
        schema = WarehouseReceivingCreate(
            import_file_id=self.import_file_id,
            warehouse_name="Cairo Logistics Depot",
            grn_items=[
                GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=100),
            ],
        )
        return create_warehouse_receiving_service(self.db, schema)

    def test_create_warehouse_receiving_and_grn_totals(self):
        schema = WarehouseReceivingCreate(
            import_file_id=self.import_file_id,
            warehouse_name="Cairo Logistics Depot",
            truck_plate_number="TRK-9988",
            driver_name="Ahmed Hassan",
            seal_number="SEAL-776655",
            seal_intact=True,
            grn_items=[
                GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=95, shortage_qty=3, damaged_qty=2),
                GrnItemSchema(item_code="ITM-02", item_name="Fittings", invoiced_qty=50, accepted_qty=50, shortage_qty=0, damaged_qty=0),
            ],
        )

        record = create_warehouse_receiving_service(self.db, schema)
        self.assertIsNotNone(record.receiving_id)
        self.assertTrue(record.grn_code.startswith("GRN-"))
        self.assertEqual(record.total_invoiced_qty, 150)
        self.assertEqual(record.total_accepted_qty, 145)
        self.assertEqual(record.total_shortage_qty, 3)
        self.assertEqual(record.total_damaged_qty, 2)
        self.assertEqual(record.discrepancy_type, "Shortage")

    def test_discrepancy_reporting_and_quarantine(self):
        record = self._create_valid_grn()

        payload = DiscrepancyReportSubmit(
            discrepancy_type="Damage",
            discrepancy_notes="2 boxes found crushed during unloading.",
            quarantine_zone_assigned=True,
            insurance_claim_filed=True,
            insurance_claim_ref="CLAIM-INS-99001",
        )

        # Gate check: filing claim without issued policy must fail
        with self.assertRaises(HTTPException):
            report_receiving_discrepancy_service(self.db, record.receiving_id, payload)

        # Attach issued policy to shipment file
        policy = CargoInsuranceCertificate(
            certificate_code="INS-CERT-2026-TEST",
            import_file_id=self.import_file_id,
            insured_entity_name="Al Sorour Trading",
            insurance_company_name="Delta Insurance",
            policy_number="DELTA-POL-99001",
            policy_type="SPECIFIC",
            coverage_clause="ICC_A",
            insured_value=100000.0,
            insured_value_egp=5000000.0,
            port_of_loading="Shanghai, China",
            port_of_discharge="Alexandria Port, Egypt",
            currency="USD",
            status="ISSUED",
            is_active=True,
        )
        self.db.add(policy)
        self.db.commit()

        # Filing claim with issued policy must succeed
        record = report_receiving_discrepancy_service(self.db, record.receiving_id, payload)
        self.assertEqual(record.discrepancy_type, "Damage")
        self.assertTrue(record.quarantine_zone_assigned)
        self.assertTrue(record.insurance_claim_filed)
        self.assertEqual(record.insurance_claim_ref, "CLAIM-INS-99001")
        self.assertEqual(record.status, "Discrepancy Reported")

    def test_soft_delete_and_restore(self):
        record = self._create_valid_grn()
        rec_id = record.receiving_id

        # Delete
        success = soft_delete_warehouse_receiving_service(self.db, rec_id)
        self.assertTrue(success)

        # Restore
        restored = restore_warehouse_receiving_service(self.db, rec_id)
        self.assertIsNotNone(restored)
        self.assertEqual(restored.receiving_id, rec_id)
        self.assertTrue(restored.is_active)

    def test_put_inspection_verdict_blocked_400_field_not_editable(self):
        record = self._create_valid_grn()
        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(inspection_verdict="ACCEPTED_FULL"),
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail["code"], "WR_FIELD_NOT_EDITABLE")

    def test_put_inspection_verdict_none_blocked_400_leaves_verdict_unchanged(self):
        record = self._create_valid_grn()
        record.inspection_protocol_number = "INSP-2026-0001"
        record.inspection_verdict = "ACCEPTED_FULL"
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(inspection_verdict=None),
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail["code"], "WR_FIELD_NOT_EDITABLE")

        self.db.refresh(record)
        self.assertEqual(record.inspection_verdict, "ACCEPTED_FULL")

    def test_put_status_transitions_allowed_and_forbidden(self):
        record = self._create_valid_grn()
        record.status = "Draft / Pending Warehouse Count"
        self.db.commit()

        # Same status returns 200 unchanged
        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(status="Draft / Pending Warehouse Count"),
        )
        self.assertEqual(updated.status, "Draft / Pending Warehouse Count")

        # Draft -> Goods Received returns 200
        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(status="Goods Received"),
        )
        self.assertEqual(updated.status, "Goods Received")

        # Goods Received -> GRN Audited returns 200
        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(status="GRN Audited"),
        )
        self.assertEqual(updated.status, "GRN Audited")

        # GRN Audited -> Closed returns 200
        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(status="Closed"),
        )
        self.assertEqual(updated.status, "Closed")

    def test_put_status_discrepancy_reported_to_closed_409(self):
        record = self._create_valid_grn()
        record.status = "Discrepancy Reported"
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(status="Closed"),
            )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_STATUS_CHANGE_NOT_ALLOWED")

    def test_put_status_change_not_allowed_409(self):
        record = self._create_valid_grn()
        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(status="Inspection Passed / Clean Receipt"),
            )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_STATUS_CHANGE_NOT_ALLOWED")

    def test_put_clears_notes_when_null(self):
        record = self._create_valid_grn()
        record.notes = "Initial notes"
        self.db.commit()

        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(notes=None),
        )
        self.assertIsNone(updated.notes)

    def test_put_items_without_protocol_recomputes_rate_and_type(self):
        record = self._create_valid_grn()
        new_items = [
            GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=95, shortage_qty=3, damaged_qty=2),
        ]
        updated = update_warehouse_receiving_service(
            self.db,
            record.receiving_id,
            WarehouseReceivingUpdate(grn_items=new_items),
        )
        self.assertEqual(updated.discrepancy_rate_percent, 5.0)
        self.assertEqual(updated.discrepancy_type, "Shortage")

    def test_put_items_with_protocol_accepted_full_and_discrepancy_is_400(self):
        record = self._create_valid_grn()
        record.inspection_protocol_number = "INSP-2026-0001"
        record.inspection_verdict = "ACCEPTED_FULL"
        self.db.commit()

        new_items = [
            GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=95, shortage_qty=3, damaged_qty=2),
        ]
        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(grn_items=new_items),
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail["code"], "WR_VERDICT_INCONSISTENT")

    def test_put_items_with_protocol_accepted_with_discrepancy_and_clean_is_400(self):
        record = self._create_valid_grn()
        record.inspection_protocol_number = "INSP-2026-0001"
        record.inspection_verdict = "ACCEPTED_WITH_DISCREPANCY"
        self.db.commit()

        new_items = [
            GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=100, shortage_qty=0, damaged_qty=0),
        ]
        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(grn_items=new_items),
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail["code"], "WR_VERDICT_INCONSISTENT")

    def test_put_items_with_protocol_damage_claim_pending_and_clean_is_400(self):
        record = self._create_valid_grn()
        record.inspection_protocol_number = "INSP-2026-0001"
        record.inspection_verdict = "DAMAGE_CLAIM_PENDING"
        self.db.commit()

        new_items = [
            GrnItemSchema(item_code="ITM-01", item_name="Pipes", invoiced_qty=100, accepted_qty=100, shortage_qty=0, damaged_qty=0),
        ]
        with self.assertRaises(HTTPException) as ctx:
            update_warehouse_receiving_service(
                self.db,
                record.receiving_id,
                WarehouseReceivingUpdate(grn_items=new_items),
            )
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.detail["code"], "WR_VERDICT_INCONSISTENT")

    def test_soft_delete_blocked_when_protocol_exists(self):
        record = self._create_valid_grn()
        record.inspection_protocol_number = "INSP-2026-0001"
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            soft_delete_warehouse_receiving_service(self.db, record.receiving_id)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_GRN_LOCKED")

    def test_soft_delete_blocked_when_insurance_claim_filed(self):
        record = self._create_valid_grn()
        record.insurance_claim_filed = True
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            soft_delete_warehouse_receiving_service(self.db, record.receiving_id)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_GRN_LOCKED")

    def test_soft_delete_blocked_when_supplier_claim_filed(self):
        record = self._create_valid_grn()
        record.supplier_claim_filed = True
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            soft_delete_warehouse_receiving_service(self.db, record.receiving_id)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_GRN_LOCKED")

    def test_soft_delete_blocked_when_quarantine_lock_active(self):
        record = self._create_valid_grn()
        record.quarantine_lock_active = True
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            soft_delete_warehouse_receiving_service(self.db, record.receiving_id)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail["code"], "WR_GRN_LOCKED")
if __name__ == "__main__":
    unittest.main()

