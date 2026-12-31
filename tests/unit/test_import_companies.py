import unittest
from datetime import date, timedelta
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.common.pagination import PageParams
from modules.import_companies.schemas import ImportCompanyCreate
from modules.import_companies.service import (
    create_import_company,
    get_all_companies,
    get_all_companies_admin_service,
    get_paginated_companies_service,
    delete_import_company,
    restore_import_company,
)
from modules.import_companies.utils import calculate_days_to_renew


class TestImportCompaniesBackend(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        Base.metadata.create_all(bind=self.engine)
        self.db = TestingSessionLocal()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_calculate_days_to_renew(self):
        future_date = date.today() + timedelta(days=45)
        days = calculate_days_to_renew(future_date)
        self.assertEqual(days, 45)

    def test_create_local_importer_success(self):
        """LOCAL_IMPORTER created with all mandatory fields and calculated renew metrics."""
        company_data = ImportCompanyCreate(
            importer_name="Pharaohs Trading Co",
            entity_type="LOCAL_IMPORTER",
            address="12 Ramses St, Cairo",
            country="Egypt",
            importer_id="IMP-100200",
            importer_id_expiry=date.today() + timedelta(days=120),
            vat_id="VAT-998877",
            vat_id_expiry=date.today() + timedelta(days=90),
            registration_number="REG-554433",
            registration_expiry=date.today() + timedelta(days=60),
        )

        created = create_import_company(self.db, company_data)
        self.assertIsNotNone(created.company_id)
        self.assertEqual(created.importer_name, "Pharaohs Trading Co")
        self.assertEqual(created.entity_type, "LOCAL_IMPORTER")
        self.assertTrue(created.is_active)
        self.assertIsNotNone(created.importer_id_days_to_renew)
        self.assertIsNotNone(created.vat_id_days_to_renew)
        self.assertIsNotNone(created.registration_days_to_renew)
        self.assertEqual(created.importer_id_days_to_renew, 120)

    def test_create_foreign_exporter_success(self):
        """FOREIGN_EXPORTER created without Egyptian IDs; renewal days are None."""
        exporter_data = ImportCompanyCreate(
            importer_name="Shenzhen Global Logistics Ltd",
            entity_type="FOREIGN_EXPORTER",
            address="Hi-Tech Industrial Park, Nanshan, Shenzhen",
            country="China",
        )

        created = create_import_company(self.db, exporter_data)
        self.assertIsNotNone(created.company_id)
        self.assertEqual(created.importer_name, "Shenzhen Global Logistics Ltd")
        self.assertEqual(created.entity_type, "FOREIGN_EXPORTER")
        self.assertTrue(created.is_active)
        self.assertIsNone(created.importer_id)
        self.assertIsNone(created.vat_id)
        self.assertIsNone(created.registration_number)
        self.assertIsNone(created.importer_id_expiry)
        self.assertIsNone(created.vat_id_expiry)
        self.assertIsNone(created.registration_expiry)
        # Verify days_to_renew are None for FOREIGN_EXPORTER
        self.assertIsNone(created.importer_id_days_to_renew)
        self.assertIsNone(created.vat_id_days_to_renew)
        self.assertIsNone(created.registration_days_to_renew)

    def test_reject_local_importer_missing_required_fields(self):
        """LOCAL_IMPORTER must supply importer_id, vat_id, registration_number with expiries."""
        base_kwargs = {
            "importer_name": "Incomplete Importer",
            "entity_type": "LOCAL_IMPORTER",
            "address": "Alexandria, Egypt",
            "country": "Egypt",
            "importer_id": "IMP-INC-01",
            "importer_id_expiry": date.today() + timedelta(days=30),
            "vat_id": "VAT-INC-01",
            "vat_id_expiry": date.today() + timedelta(days=30),
            "registration_number": "REG-INC-01",
            "registration_expiry": date.today() + timedelta(days=30),
        }

        # 1. Missing importer_id
        kw = dict(base_kwargs, importer_id=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("كود المستورد", cm.exception.detail)

        # 2. Missing importer_id_expiry
        kw = dict(base_kwargs, importer_id_expiry=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تاريخ انتهاء كود المستورد", cm.exception.detail)

        # 3. Missing vat_id
        kw = dict(base_kwargs, vat_id=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("التسجيل الضريبي", cm.exception.detail)

        # 4. Missing vat_id_expiry
        kw = dict(base_kwargs, vat_id_expiry=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تاريخ انتهاء التسجيل الضريبي", cm.exception.detail)

        # 5. Missing registration_number
        kw = dict(base_kwargs, registration_number=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("السجل التجاري", cm.exception.detail)

        # 6. Missing registration_expiry
        kw = dict(base_kwargs, registration_expiry=None)
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(**kw))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تاريخ انتهاء السجل التجاري", cm.exception.detail)

    def test_reject_foreign_exporter_with_egyptian_data(self):
        """FOREIGN_EXPORTER must reject any Egyptian local identifiers."""
        # 1. Foreign exporter with importer_id
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Foreign Seller A",
                entity_type="FOREIGN_EXPORTER",
                country="Germany",
                importer_id="IMP-GER-01"
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تخص المستورد المصري فقط", cm.exception.detail)

        # 2. Foreign exporter with vat_id
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Foreign Seller B",
                entity_type="FOREIGN_EXPORTER",
                country="Italy",
                vat_id="VAT-ITA-01"
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تخص المستورد المصري فقط", cm.exception.detail)

        # 3. Foreign exporter with registration_number
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Foreign Seller C",
                entity_type="FOREIGN_EXPORTER",
                country="Spain",
                registration_number="REG-SPA-01"
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("تخص المستورد المصري فقط", cm.exception.detail)

    def test_duplicate_local_importer_identifiers_rejected(self):
        """Unique Egyptian identifiers cannot be duplicated among local importers."""
        create_import_company(self.db, ImportCompanyCreate(
            importer_name="Original Company",
            entity_type="LOCAL_IMPORTER",
            importer_id="IMP-ORIGINAL",
            importer_id_expiry=date.today() + timedelta(days=365),
            vat_id="VAT-ORIGINAL",
            vat_id_expiry=date.today() + timedelta(days=365),
            registration_number="REG-ORIGINAL",
            registration_expiry=date.today() + timedelta(days=365),
        ))

        # Duplicate importer_id
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Second Company",
                entity_type="LOCAL_IMPORTER",
                importer_id="IMP-ORIGINAL",
                importer_id_expiry=date.today() + timedelta(days=365),
                vat_id="VAT-UNIQUE-1",
                vat_id_expiry=date.today() + timedelta(days=365),
                registration_number="REG-UNIQUE-1",
                registration_expiry=date.today() + timedelta(days=365),
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("كود المستورد", cm.exception.detail)

        # Duplicate vat_id
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Third Company",
                entity_type="LOCAL_IMPORTER",
                importer_id="IMP-UNIQUE-2",
                importer_id_expiry=date.today() + timedelta(days=365),
                vat_id="VAT-ORIGINAL",
                vat_id_expiry=date.today() + timedelta(days=365),
                registration_number="REG-UNIQUE-2",
                registration_expiry=date.today() + timedelta(days=365),
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("التسجيل الضريبي", cm.exception.detail)

        # Duplicate registration_number
        with self.assertRaises(HTTPException) as cm:
            create_import_company(self.db, ImportCompanyCreate(
                importer_name="Fourth Company",
                entity_type="LOCAL_IMPORTER",
                importer_id="IMP-UNIQUE-3",
                importer_id_expiry=date.today() + timedelta(days=365),
                vat_id="VAT-UNIQUE-3",
                vat_id_expiry=date.today() + timedelta(days=365),
                registration_number="REG-ORIGINAL",
                registration_expiry=date.today() + timedelta(days=365),
            ))
        self.assertEqual(cm.exception.status_code, 400)
        self.assertIn("السجل التجاري", cm.exception.detail)

    def test_filter_by_entity_type(self):
        """Filtering by entity_type works in get_all_companies and paginated queries."""
        create_import_company(self.db, ImportCompanyCreate(
            importer_name="Cairo Nile Trade Co",
            entity_type="LOCAL_IMPORTER",
            importer_id="IMP-LOC-01",
            importer_id_expiry=date.today(),
            vat_id="VAT-LOC-01",
            vat_id_expiry=date.today(),
            registration_number="REG-LOC-01",
            registration_expiry=date.today(),
        ))
        create_import_company(self.db, ImportCompanyCreate(
            importer_name="Alexandria Maritime Logistics",
            entity_type="LOCAL_IMPORTER",
            importer_id="IMP-LOC-02",
            importer_id_expiry=date.today(),
            vat_id="VAT-LOC-02",
            vat_id_expiry=date.today(),
            registration_number="REG-LOC-02",
            registration_expiry=date.today(),
        ))
        create_import_company(self.db, ImportCompanyCreate(
            importer_name="Shanghai Electronics Corp",
            entity_type="FOREIGN_EXPORTER",
            country="China",
        ))
        create_import_company(self.db, ImportCompanyCreate(
            importer_name="Hamburg Machinery Export GMBH",
            entity_type="FOREIGN_EXPORTER",
            country="Germany",
        ))

        # 1. get_all_companies with filter
        locals_only = get_all_companies(self.db, entity_type="LOCAL_IMPORTER")
        self.assertEqual(len(locals_only), 2)
        self.assertTrue(all(c.entity_type == "LOCAL_IMPORTER" for c in locals_only))

        foreign_only = get_all_companies(self.db, entity_type="FOREIGN_EXPORTER")
        self.assertEqual(len(foreign_only), 2)
        self.assertTrue(all(c.entity_type == "FOREIGN_EXPORTER" for c in foreign_only))

        all_active = get_all_companies(self.db)
        self.assertEqual(len(all_active), 4)

        # 2. get_paginated_companies_service with filter
        paginated_locals = get_paginated_companies_service(
            self.db,
            params=PageParams(page=1, page_size=10),
            entity_type="LOCAL_IMPORTER"
        )
        self.assertEqual(paginated_locals["total"], 2)
        self.assertEqual(len(paginated_locals["items"]), 2)

        paginated_foreign = get_paginated_companies_service(
            self.db,
            params=PageParams(page=1, page_size=10),
            entity_type="FOREIGN_EXPORTER"
        )
        self.assertEqual(paginated_foreign["total"], 2)
        self.assertEqual(len(paginated_foreign["items"]), 2)

    def test_get_active_companies_filtering(self):
        c1 = create_import_company(self.db, ImportCompanyCreate(
            importer_name="Company A",
            address="Address A",
            country="Egypt",
            importer_id="IMP-A",
            importer_id_expiry=date.today(),
            vat_id="VAT-A",
            vat_id_expiry=date.today(),
            registration_number="REG-A",
            registration_expiry=date.today(),
        ))

        companies = get_all_companies(self.db)
        self.assertEqual(len(companies), 1)

        # Soft Delete
        delete_import_company(self.db, c1.company_id, expected_version=c1.version)

        active_companies = get_all_companies(self.db)
        self.assertEqual(len(active_companies), 0)

    def test_restore_company(self):
        c1 = create_import_company(self.db, ImportCompanyCreate(
            importer_name="Company B",
            address="Address B",
            country="Egypt",
            importer_id="IMP-B",
            importer_id_expiry=date.today(),
            vat_id="VAT-B",
            vat_id_expiry=date.today(),
            registration_number="REG-B",
            registration_expiry=date.today(),
        ))

        deleted = delete_import_company(self.db, c1.company_id, expected_version=c1.version)
        restored = restore_import_company(self.db, c1.company_id, expected_version=deleted.version)
        self.assertTrue(restored.is_active)

        active = get_all_companies(self.db)
        self.assertEqual(len(active), 1)

    def test_nafeza_token_encrypted_at_rest_and_audit_sanitized(self):
        from modules.audit_logs.model import AuditLog
        from modules.import_companies.schemas import ImportCompanyResponse, ImportCompanyUpdate
        from modules.import_companies.service import update_import_company

        # 1. Create company with token
        c = create_import_company(self.db, ImportCompanyCreate(
            importer_name="Secure Importer Ltd",
            address="Free Zone, Alexandria",
            country="Egypt",
            importer_id="IMP-SEC-01",
            importer_id_expiry=date.today(),
            vat_id="VAT-SEC-01",
            vat_id_expiry=date.today(),
            registration_number="REG-SEC-01",
            registration_expiry=date.today(),
            nafeza_token="NFT-SECRET-TOKEN-9988",
        ))

        # Check DB column is encrypted
        self.assertIsNotNone(c.nafeza_token)
        self.assertTrue(c.nafeza_token.startswith("enc:"))
        self.assertNotEqual(c.nafeza_token, "NFT-SECRET-TOKEN-9988")
        self.assertTrue(c.has_nafeza_token)
        self.assertEqual(c.masked_nafeza_token, "****9988")

        # Check response schema sanitization
        resp = ImportCompanyResponse.model_validate(c)
        self.assertIsNone(resp.nafeza_token)
        self.assertTrue(resp.has_nafeza_token)
        self.assertEqual(resp.masked_nafeza_token, "****9988")

        # Check audit log does not leak the secret token
        create_audit = self.db.query(AuditLog).filter(
            AuditLog.entity_type == "ImportCompany",
            AuditLog.entity_id == c.company_id,
            AuditLog.action == "CREATE"
        ).first()
        self.assertIsNotNone(create_audit)
        import json
        audit_data = json.loads(create_audit.new_values)
        self.assertNotIn("nafeza_token", audit_data)
        self.assertTrue(audit_data.get("has_nafeza_token"))

        # 2. Update company with new token
        updated = update_import_company(self.db, c.company_id, ImportCompanyUpdate(
            nafeza_token="NFT-UPDATED-KEY-7766",
            version=c.version,
        ))
        self.assertIsNotNone(updated)
        self.assertTrue(updated.nafeza_token.startswith("enc:"))
        self.assertEqual(updated.masked_nafeza_token, "****7766")

        # Check update audit log
        update_audit = self.db.query(AuditLog).filter(
            AuditLog.entity_type == "ImportCompany",
            AuditLog.entity_id == c.company_id,
            AuditLog.action == "UPDATE"
        ).first()
        self.assertIsNotNone(update_audit)
        upd_new = json.loads(update_audit.new_values)
        self.assertNotIn("nafeza_token", upd_new)
        self.assertTrue(upd_new.get("has_nafeza_token"))

    def test_whitelist_dynamic_fields_persist_partial_update_and_clear(self):
        from modules.goeic.model import CompanyGoeicRegistration
        from modules.import_companies.schemas import ImportCompanyResponse, ImportCompanyUpdate
        from modules.import_companies.service import update_import_company

        created = create_import_company(
            self.db,
            ImportCompanyCreate(
                importer_name="WL Importer Co",
                entity_type="LOCAL_IMPORTER",
                address="Cairo",
                country="Egypt",
                importer_id="IMP-WL-01",
                importer_id_expiry=date.today() + timedelta(days=365),
                vat_id="VAT-WL-01",
                vat_id_expiry=date.today() + timedelta(days=365),
                registration_number="REG-WL-01",
                registration_expiry=date.today() + timedelta(days=365),
                white_list_registered=True,
                white_list_expiry=date.today() + timedelta(days=180),
                white_list_distribution_centers=[
                    {"name": "Alex Warehouse", "country": "Egypt", "address": "Borg El Arab"}
                ],
                white_list_registered_industries=[
                    {
                        "factory": "Partner Plant",
                        "country": "Germany",
                        "industry": "Machinery",
                        "hs_codes": ["8421.39"],
                    }
                ],
            ),
        )
        resp = ImportCompanyResponse.model_validate(created)
        self.assertEqual(len(resp.white_list_distribution_centers), 1)
        self.assertEqual(len(resp.white_list_registered_industries), 1)

        goeic_wl = (
            self.db.query(CompanyGoeicRegistration)
            .filter(
                CompanyGoeicRegistration.company_id == created.company_id,
                CompanyGoeicRegistration.registration_type == "WHITE_LIST_770",
            )
            .first()
        )
        self.assertIsNotNone(goeic_wl)
        self.assertEqual(len(goeic_wl.parsed_distribution_centers), 1)
        self.assertEqual(goeic_wl.parsed_hs_codes, ["8421.39"])

        # Partial update of distribution centers only preserves registered industries
        updated = update_import_company(
            self.db,
            created.company_id,
            ImportCompanyUpdate(
                white_list_distribution_centers=[
                    {"name": "Alex Warehouse", "country": "Egypt"},
                    {"name": "Suez Hub", "country": "Egypt"},
                ],
                version=created.version,
            ),
        )
        upd_resp = ImportCompanyResponse.model_validate(updated)
        self.assertEqual(len(upd_resp.white_list_distribution_centers), 2)
        self.assertEqual(len(upd_resp.white_list_registered_industries), 1)

        # Unchecking clears both company and GOEIC registration fields
        cleared = update_import_company(
            self.db,
            created.company_id,
            ImportCompanyUpdate(white_list_registered=False, version=updated.version),
        )
        cleared_resp = ImportCompanyResponse.model_validate(cleared)
        self.assertFalse(cleared_resp.white_list_registered)
        self.assertIsNone(cleared_resp.white_list_distribution_centers)
        self.assertIsNone(cleared_resp.white_list_registered_industries)
        self.db.refresh(goeic_wl)
        self.assertIsNone(goeic_wl.approved_distribution_centers)
        self.assertIsNone(goeic_wl.approved_factories_and_origins)
        self.assertIsNone(goeic_wl.approved_hs_codes)


if __name__ == "__main__":
    unittest.main()
