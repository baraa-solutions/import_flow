import unittest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
import modules.audit_logs.model
from modules.suppliers.schemas import SupplierCreate, SupplierResponse, SupplierUpdate
from modules.suppliers.service import (
    create_supplier_service,
    get_all_suppliers_service,
    delete_supplier_service,
    restore_supplier_service,
    update_supplier_service,
    generate_supplier_code,
)

class TestSuppliersBackend(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        Base.metadata.create_all(bind=self.engine)
        self.db = TestingSessionLocal()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_supplier_code_generation(self):
        code1 = generate_supplier_code(self.db)
        self.assertEqual(code1, "SUP-000001")

    def test_create_supplier_service(self):
        supplier_data = SupplierCreate(
            company_name="Zhejiang Industrial Co",
            supplier_type="Manufacturer",
            registration_type="Factory",
            foreign_exporter_id="EXP-CN-8899",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Hangzhou, Zhejiang, China",
            email="export@zhejiang.cn",
            brands="Zhejiang Tools",
        )

        created = create_supplier_service(self.db, supplier_data)
        self.assertIsNotNone(created)
        self.assertIsNotNone(created.supplier_id)
        self.assertEqual(created.supplier_code, "SUP-000001")
        self.assertEqual(created.company_name, "Zhejiang Industrial Co")
        self.assertTrue(created.is_active)

    def test_duplicate_foreign_exporter_id(self):
        supplier_data = SupplierCreate(
            company_name="Supplier 1",
            supplier_type="Trader",
            registration_type="Company",
            foreign_exporter_id="EXP-DUP-1",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin, Germany",
        )
        create_supplier_service(self.db, supplier_data)

        # Attempt duplicate
        with self.assertRaises(HTTPException) as ctx:
            create_supplier_service(self.db, supplier_data)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_soft_delete_and_restore_supplier(self):
        supplier_data = SupplierCreate(
            company_name="Milan SRL",
            supplier_type="Manufacturer",
            registration_type="Company",
            foreign_exporter_id="EXP-IT-100",
            foreign_exporter_country="Italy",
            foreign_exporter_country_code="IT",
            address="Milan, Italy",
        )
        created = create_supplier_service(self.db, supplier_data)

        # Delete
        deleted = delete_supplier_service(self.db, created.supplier_id, expected_version=created.version)
        active = get_all_suppliers_service(self.db)
        self.assertEqual(len(active), 0)

        # Restore
        restored = restore_supplier_service(self.db, created.supplier_id, expected_version=deleted.version)
        self.assertTrue(restored.is_active)
        active_after_restore = get_all_suppliers_service(self.db)
        self.assertEqual(len(active_after_restore), 1)

    def test_whitelist_dynamic_fields_persist_and_clear(self):
        created = create_supplier_service(
            self.db,
            SupplierCreate(
                company_name="WL Dynamic Supplier",
                supplier_type="Manufacturer",
                registration_type="Factory",
                foreign_exporter_id="EXP-WL-DYN-1",
                foreign_exporter_country="China",
                foreign_exporter_country_code="CN",
                address="Shanghai, China",
                white_list_registered=True,
                white_list_distribution_centers=[
                    {"name": "Cairo Hub", "country": "Egypt", "address": "10th of Ramadan"}
                ],
                white_list_registered_industries=[
                    {
                        "factory": "Shanghai Main Plant",
                        "country": "China",
                        "industry": "Appliances",
                        "hs_codes": ["8418.10", "8415"],
                    }
                ],
            ),
        )
        resp = SupplierResponse.model_validate(created)
        self.assertEqual(len(resp.white_list_distribution_centers), 1)
        self.assertEqual(resp.white_list_distribution_centers[0]["name"], "Cairo Hub")
        self.assertEqual(len(resp.white_list_registered_industries), 1)
        self.assertEqual(resp.white_list_registered_industries[0]["hs_codes"], ["8418.10", "8415"])

        # Invalid HS code rejected while white_list_registered=True
        with self.assertRaises(HTTPException) as ctx:
            update_supplier_service(
                self.db,
                created.supplier_id,
                SupplierUpdate(
                    white_list_registered=True,
                    white_list_registered_industries=[
                        {"factory": "Plant", "hs_codes": ["BAD-HS"]}
                    ],
                    version=created.version,
                ),
            )
        self.assertEqual(ctx.exception.status_code, 422)

        # Unchecking white_list_registered clears dynamic fields
        cleared = update_supplier_service(
            self.db,
            created.supplier_id,
            SupplierUpdate(white_list_registered=False, version=created.version),
        )
        cleared_resp = SupplierResponse.model_validate(cleared)
        self.assertFalse(cleared_resp.white_list_registered)
        self.assertIsNone(cleared_resp.white_list_distribution_centers)
        self.assertIsNone(cleared_resp.white_list_registered_industries)

if __name__ == "__main__":
    unittest.main()
