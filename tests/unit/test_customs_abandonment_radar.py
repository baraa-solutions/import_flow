import hashlib
import json

import pytest
from datetime import date, datetime, timedelta, timezone
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

import main
from modules.audit_logs.model import AuditLog
from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase
from modules.customs_abandonment import service as radar_service
from modules.import_documentation.model import ShipmentDocumentItem
from modules.import_files.model import ImportFile
from database.database import engine, get_db
from sqlalchemy.orm import Session
from modules.customs_abandonment.service import (
    evaluate_abandonment_risk,
    get_customs_abandonment_summary_service,
    list_radars_service,
    record_warehouse_transfer,
    resolve_radar_service,
    create_radar_service,
    recalculate_open_files_service,
    generate_extension_letter_draft,
    request_extension_service,
    grant_extension_service,
)
from modules.customs_abandonment.schemas import (
    CustomsAbandonmentRadarCreate,
    ExtensionRequestCreate,
    ExtensionGrantCreate,
)


@pytest.fixture
def db_session():
    # The services commit internally. Roll the outer transaction back per case.
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="rollback_only") as session:
                yield session
        finally:
            if transaction.is_active:
                transaction.rollback()


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


class ArchiveFixture(DeclarativeBase):
    """Model the separate shipment archive only inside the test transaction."""


class ShipmentDocumentVersion(ArchiveFixture):
    __tablename__ = "shipment_document_versions"
    __table_args__ = {"prefixes": ["TEMPORARY"]}
    version_id = Column(Integer, primary_key=True)
    document_id = Column(Integer, nullable=False)
    version_number = Column(Integer, nullable=False)
    file_name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_size_bytes = Column(Integer, default=0)
    sha256_hash = Column(String)
    is_active = Column(Boolean, default=True)
    is_current = Column(Boolean, default=True)
    uploaded_at = Column(DateTime, default=datetime(2026, 12, 18, tzinfo=timezone.utc), nullable=False)


@pytest.fixture
def transfer_case(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(radar_service, "app_base_dir", lambda: tmp_path)
    archive = tmp_path / "uploads" / "import_documents"
    archive.mkdir(parents=True)
    shipment = ImportFile(import_file_code="IMP-TR", company_name="Example", supplier_name="Example")
    db_session.add(shipment)
    db_session.flush()
    radar = create_radar_service(db_session, CustomsAbandonmentRadarCreate(
        import_file_id=shipment.import_file_id, import_file_code="IMP-TR",
        arrival_date=date.today() - timedelta(days=65),
    ))
    document = ShipmentDocumentItem(
        document_code="DOC-TR", import_file_id=shipment.import_file_id,
        doc_name="مستند نقل إلى مستودع المهمل", doc_number="MOVE-001", status="Approved",
    )
    db_session.add(document)
    db_session.flush()
    content = b"transfer record"
    ArchiveFixture.metadata.create_all(db_session.connection())
    (archive / "transfer.pdf").write_bytes(content)
    version = ShipmentDocumentVersion(
        document_id=document.document_id, version_number=1, file_name="transfer.pdf",
        file_path="transfer.pdf", file_size_bytes=len(content), sha256_hash=hashlib.sha256(content).hexdigest(),
        uploaded_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
    )
    db_session.add(version)
    db_session.commit()
    return radar, document, version


class TestCustomsAbandonmentRadar:
    def test_no_archive_cannot_authorize_transfer(self, db_session):
        radar = create_radar_service(db_session, CustomsAbandonmentRadarCreate(
            import_file_code="NO-ARCHIVE", arrival_date=date.today() - timedelta(days=65),
        ))
        with pytest.raises(HTTPException) as error:
            record_warehouse_transfer(db_session, radar.radar_id, "MOVE-001", "reviewer")
        assert error.value.status_code == 409
        db_session.refresh(radar)
        assert radar.abandonment_status == "NEEDS_REVIEW"
        assert not db_session.query(AuditLog).filter_by(action="WAREHOUSE_TRANSFER").count()

    @pytest.mark.parametrize("pending", [False, True])
    def test_expiry_requires_review_without_erasing_pending_request(self, db_session, pending):
        arrival = date.today() - timedelta(days=59)
        radar = create_radar_service(db_session, CustomsAbandonmentRadarCreate(
            import_file_code="REVIEW", arrival_date=arrival,
        ))
        if pending:
            request_extension_service(db_session, radar.radar_id, ExtensionRequestCreate(
                reason="Pending inspection", extension_request_ref="REQ-1",
                version=radar.version,
            ))
        assert get_customs_abandonment_summary_service(db_session).extension_pending_count == int(pending)
        for elapsed in (60, 61):
            recalculate_open_files_service(db_session, arrival + timedelta(days=elapsed))
            db_session.refresh(radar)
            assert radar.abandonment_status == "NEEDS_REVIEW"
            assert radar.days_remaining == 60 - elapsed
            assert radar.extension_requested is pending
            if pending:
                assert radar.extension_request_ref == "REQ-1"
            rows, count = list_radars_service(db_session, abandonment_status="NEEDS_REVIEW")
            assert count == 1 and rows == [radar]
            summary = get_customs_abandonment_summary_service(db_session)
            assert summary.moved_to_warehouse_count == 0
            # Summary counts lifecycle states only. The request and reference remain on the file.
            assert summary.extension_pending_count == 0
            assert summary.under_inventory_count == 1
        db_session.refresh(radar)
        grant_extension_service(db_session, radar.radar_id, ExtensionGrantCreate(
            extension_granted_until=arrival + timedelta(days=90),
            version=radar.version,
        ))
        assert radar.abandonment_status == "ACTIVE_CLEARING"
        assert radar.days_remaining == 31

    def test_first_discovery_and_resolved_records(self, db_session):
        db_session.add(ImportFile(
            import_file_code="DISCOVER", company_name="Example", supplier_name="Example",
            file_opening_date=date.today() - timedelta(days=70),
        ))
        db_session.commit()
        recalculate_open_files_service(db_session)
        rows, total = list_radars_service(db_session, search="DISCOVER")
        assert total == 1 and rows[0].abandonment_status == "NEEDS_REVIEW"
        resolve_radar_service(db_session, rows[0].radar_id, expected_version=rows[0].version)
        recalculate_open_files_service(db_session)
        assert rows[0].abandonment_status == "RESOLVED_RELEASED"
        assert list_radars_service(db_session, search="DISCOVER")[1] == 1

    @pytest.mark.parametrize("fault", [
        "other_shipment", "draft", "wrong_kind", "archived", "inactive_version",
        "superseded", "missing_file", "changed_file", "unknown_number", "ambiguous", "size_mismatch", "outside_archive",
    ])
    def test_transfer_requires_current_matching_evidence(self, db_session, transfer_case, fault):
        radar, doc, version = transfer_case
        if fault == "other_shipment":
            other = ImportFile(import_file_code="OTHER", company_name="X", supplier_name="Y")
            db_session.add(other)
            db_session.flush()
            doc.import_file_id = other.import_file_id
        elif fault == "draft":
            doc.status = "Draft"
        elif fault == "wrong_kind":
            doc.doc_name = "Invoice"
        elif fault == "archived":
            doc.is_active = False
        elif fault == "inactive_version":
            version.is_active = False
        elif fault == "superseded":
            version.is_current = False
        elif fault == "missing_file":
            version.file_path = "missing.pdf"
        elif fault == "size_mismatch":
            version.file_size_bytes += 1
        elif fault == "outside_archive":
            version.file_path = "../transfer.pdf"
        elif fault == "changed_file":
            version.sha256_hash = "0" * 64
        elif fault == "ambiguous":
            db_session.add(ShipmentDocumentVersion(
                document_id=doc.document_id, version_number=2, file_name="v2.pdf",
                file_path="v2.pdf", is_current=True,
                uploaded_at=datetime(2026, 12, 18, tzinfo=timezone.utc),
            ))
        db_session.commit()
        number = "MISSING" if fault == "unknown_number" else doc.doc_number
        with pytest.raises(HTTPException) as error:
            record_warehouse_transfer(db_session, radar.radar_id, number, "reviewer")
        assert error.value.status_code in {404, 409}
        db_session.refresh(radar)
        assert radar.abandonment_status == "NEEDS_REVIEW"
        assert not db_session.query(AuditLog).filter_by(action="WAREHOUSE_TRANSFER").count()

    def test_unlinked_radar_cannot_borrow_evidence(self, db_session, transfer_case):
        _, doc, _ = transfer_case
        unlinked = create_radar_service(db_session, CustomsAbandonmentRadarCreate(
            import_file_code="UNLINKED", arrival_date=date.today() - timedelta(days=61),
        ))
        with pytest.raises(HTTPException) as error:
            record_warehouse_transfer(db_session, unlinked.radar_id, doc.doc_number, "reviewer")
        assert error.value.status_code == 409
        assert unlinked.abandonment_status == "NEEDS_REVIEW"

    def test_transfer_is_audited_and_cannot_be_replayed(self, client, db_session, transfer_case):
        radar, doc, version = transfer_case
        url = f"/api/v1/customs-abandonment/radars/{radar.radar_id}"
        for target in ("MOVED_TO_ABANDONED_WAREHOUSE", "AUCTION_SCHEDULED"):
            response = client.put(url, json={"abandonment_status": target, "notes": doc.doc_number})
            assert response.status_code == 409
        assert client.put(url, json={"official_letter_issued": True}).status_code == 409
        assert client.post(url + "/warehouse-transfer", json={"document_number": "  "}).status_code == 422
        data = {"document_number": doc.doc_number, "version": radar.version}
        recorded = client.post(url + "/warehouse-transfer", json=data)
        assert recorded.status_code == 200, recorded.text
        assert recorded.json()["abandonment_status"] == "MOVED_TO_ABANDONED_WAREHOUSE"
        assert client.post(url + "/warehouse-transfer", json=data).status_code == 409
        recalculate_open_files_service(db_session)
        db_session.refresh(radar)
        assert radar.abandonment_status == "MOVED_TO_ABANDONED_WAREHOUSE"
        audit = db_session.query(AuditLog).filter_by(action="WAREHOUSE_TRANSFER").one()
        assert audit.entity_id == radar.radar_id and audit.performed_by == radar.updated_by
        assert json.loads(audit.old_values)["abandonment_status"] == "NEEDS_REVIEW"
        assert json.loads(audit.new_values)["version_id"] == version.version_id
        assert json.loads(audit.new_values)["sha256"] == version.sha256_hash
        with pytest.raises(HTTPException):
            request_extension_service(db_session, radar.radar_id, ExtensionRequestCreate(reason="late"))
        with pytest.raises(HTTPException):
            grant_extension_service(db_session, radar.radar_id, ExtensionGrantCreate(
                extension_granted_until=date.today() + timedelta(days=10),
            ))

    def test_hold_preserves_previously_issued_history(self, db_session, transfer_case):
        radar, _, _ = transfer_case
        radar.official_letter_issued = True
        db_session.commit()
        with pytest.raises(HTTPException) as blocked:
            generate_extension_letter_draft(db_session, radar.radar_id)
        assert blocked.value.status_code == 409
        db_session.refresh(radar)
        assert radar.official_letter_issued is True


    def test_seaport_countdown_60_days(self):
        """Keep the existing seaport planning estimate."""
        arrival = date(2026, 5, 1)
        curr = date(2026, 5, 11)  # 10 days in port

        max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type="SEAPORT",
            arrival_date=arrival,
            current_date=curr,
        )

        assert max_days == 60
        assert days_in == 10
        assert days_rem == 50
        assert risk == "NORMAL"

    def test_dry_port_and_airport_countdown_30_days(self):
        """Keep the existing dry port and airport planning estimate."""
        arrival = date(2026, 5, 1)
        curr = date(2026, 5, 11)  # 10 days in port

        max_days, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type="AIRPORT",
            arrival_date=arrival,
            current_date=curr,
        )

        assert max_days == 30
        assert days_in == 10
        assert days_rem == 20
        assert risk == "NORMAL"

        # Also test DRY_PORT
        max_days_dry, _, days_rem_dry, _ = evaluate_abandonment_risk(
            port_type="DRY_PORT",
            arrival_date=arrival,
            current_date=curr,
        )
        assert max_days_dry == 30
        assert days_rem_dry == 20

    def test_risk_level_warning_15_days(self):
        """Warning level triggers when 8 to 15 days remain."""
        arrival = date(2026, 5, 1)
        # Seaport: 60 - 48 = 12 days remaining -> WARNING_15_DAYS
        curr = arrival + timedelta(days=48)

        _, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type="SEAPORT",
            arrival_date=arrival,
            current_date=curr,
        )

        assert days_rem == 12
        assert risk == "WARNING_15_DAYS"

    def test_risk_level_critical_7_days(self):
        """Critical level triggers when 1 to 7 days remain."""
        arrival = date(2026, 5, 1)
        # Seaport: 60 - 55 = 5 days remaining -> CRITICAL_7_DAYS
        curr = arrival + timedelta(days=55)

        _, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type="SEAPORT",
            arrival_date=arrival,
            current_date=curr,
        )

        assert days_rem == 5
        assert risk == "CRITICAL_7_DAYS"

    def test_risk_level_under_abandonment_inventory(self):
        """When legal days expire (days_remaining <= 0), cargo enters statutory inventory."""
        arrival = date(2026, 5, 1)
        # Seaport: 60 days elapsed + 1 = 61 days -> days_rem = -1
        curr = arrival + timedelta(days=61)

        _, days_in, days_rem, risk = evaluate_abandonment_risk(
            port_type="SEAPORT",
            arrival_date=arrival,
            current_date=curr,
        )

        assert days_rem <= 0
        assert risk == "UNDER_ABANDONMENT_INVENTORY"

    def test_extension_request_and_grant_workflow(self, db_session):
        """Extension approval resets legal days and reduces risk level."""
        arrival = date.today() - timedelta(days=55)  # 5 days remaining (CRITICAL)

        radar = create_radar_service(
            db_session,
            CustomsAbandonmentRadarCreate(
                import_file_code="IMP-2026-TEST01",
                port_type="SEAPORT",
                port_name="El Dekheila Port",
                arrival_date=arrival,
                importer_name="Sorour Logistics Trading",
                cargo_description="Industrial Transformers",
            ),
        )

        assert radar.risk_level == "CRITICAL_7_DAYS"
        assert radar.abandonment_status == "ACTIVE_CLEARING"

        # Request extension
        req_payload = ExtensionRequestCreate(
            reason="Waiting for Radiation Safety and GOIEC chemical approval",
            requested_days=30,
            version=radar.version,
        )
        updated_req = request_extension_service(db_session, radar.radar_id, req_payload)
        assert updated_req.extension_requested is True
        assert updated_req.abandonment_status == "EXTENSION_PENDING"

        # Grant extension for 30 additional days (total 90 days from arrival)
        grant_date = arrival + timedelta(days=90)
        grant_payload = ExtensionGrantCreate(
            extension_granted_until=grant_date,
            official_approval_ref="DECREE-CUST-8802/2026",
            notes="Extension granted by Customs Central Director",
            version=updated_req.version,
        )
        granted_radar = grant_extension_service(db_session, radar.radar_id, grant_payload)
        assert granted_radar.max_legal_days == 90
        assert granted_radar.days_remaining == 35  # 90 - 55 = 35
        assert granted_radar.risk_level == "NORMAL"
        assert granted_radar.abandonment_status == "ACTIVE_CLEARING"

    def test_extension_letter_hold_does_not_mark_issued(self, db_session):
        """Block issuance even when a reason and duration are provided."""
        arrival = date.today() - timedelta(days=52)

        radar = create_radar_service(
            db_session,
            CustomsAbandonmentRadarCreate(
                import_file_code="IMP-2026-LET01",
                port_type="SEAPORT",
                port_name="ميناء الإسكندرية البحري",
                arrival_date=arrival,
                importer_name="شركة سرور للاستيراد والتصدير",
                cargo_description="خط إنتاج وتصنيع متكامل",
                bl_number="MEDU99887766",
                customs_declaration_no="46/2026/12345",
                acid_number="1987654321098765432",
            ),
        )

        assert radar.official_letter_issued is False
        with pytest.raises(HTTPException) as blocked:
            generate_extension_letter_draft(
                db_session,
                radar_id=radar.radar_id,
                requested_days=30,
                reason="انتظار نتائج الفحص",
            )

        assert blocked.value.status_code == status.HTTP_409_CONFLICT
        assert blocked.value.detail == "السند القانوني قيد المراجعة"
        db_session.refresh(radar)
        assert radar.official_letter_issued is False

    def test_recalculate_open_files(self, db_session):
        """Recalculation engine updates countdown and status across active records."""
        arr_norm = date.today() - timedelta(days=10)
        arr_warn = date.today() - timedelta(days=48)
        arr_crit = date.today() - timedelta(days=56)

        create_radar_service(db_session, CustomsAbandonmentRadarCreate(import_file_code="F-NORM", port_type="SEAPORT", arrival_date=arr_norm))
        create_radar_service(db_session, CustomsAbandonmentRadarCreate(import_file_code="F-WARN", port_type="SEAPORT", arrival_date=arr_warn))
        create_radar_service(db_session, CustomsAbandonmentRadarCreate(import_file_code="F-CRIT", port_type="SEAPORT", arrival_date=arr_crit))

        result = recalculate_open_files_service(db_session)
        assert result.total_evaluated >= 3
        assert result.critical_count >= 1
        assert result.warning_count >= 1
        assert result.normal_count >= 1

    def test_api_customs_abandonment_endpoints(self, client, db_session):
        """Test API endpoints under /api/v1/customs-abandonment."""
        # 1. POST /radars
        payload = {
            "import_file_code": "IMP-2026-API01",
            "port_type": "SEAPORT",
            "port_name": "Ain Sokhna Port",
            "arrival_date": str(date.today() - timedelta(days=54)),
            "importer_name": "Egyptian Engineering Co.",
            "cargo_description": "Solar Panels",
            "bl_number": "COSU654321",
        }
        res = client.post("/api/v1/customs-abandonment/radars", json=payload)
        assert res.status_code == status.HTTP_201_CREATED
        data = res.json()
        radar_id = data["radar_id"]
        assert data["risk_level"] == "CRITICAL_7_DAYS"

        # 2. GET /radars
        res_list = client.get("/api/v1/customs-abandonment/radars?risk_level=CRITICAL_7_DAYS")
        assert res_list.status_code == status.HTTP_200_OK
        assert len(res_list.json()) >= 1

        # 3. GET /radars/summary
        res_sum = client.get("/api/v1/customs-abandonment/radars/summary")
        assert res_sum.status_code == status.HTTP_200_OK
        summary = res_sum.json()
        assert summary["total_radars"] >= 1
        assert summary["critical_7_days_count"] >= 1

        # 4. POST /radars/{radar_id}/request-extension
        ext_req = {
            "reason": "Clearance delayed awaiting GOIEC certification",
            "requested_days": 30,
            "version": data["version"],
        }
        res_ext = client.post(f"/api/v1/customs-abandonment/radars/{radar_id}/request-extension", json=ext_req)
        assert res_ext.status_code == status.HTTP_200_OK
        assert res_ext.json()["abandonment_status"] == "EXTENSION_PENDING"

        # 5. GET /radars/{radar_id}/extension-letter-draft
        res_let = client.get(f"/api/v1/customs-abandonment/radars/{radar_id}/extension-letter-draft")
        assert res_let.status_code == status.HTTP_409_CONFLICT
        assert res_let.headers["cache-control"] == "no-store"
        assert res_let.json() == {"detail": "السند القانوني قيد المراجعة"}

        # 6. POST /radars/{radar_id}/grant-extension
        grant_date = str(date.today() + timedelta(days=25))
        grant_req = {
            "extension_granted_until": grant_date,
            "official_approval_ref": "MIN-DEC-1209",
            "notes": "Approved by Customs Undersecretary",
            "version": res_ext.json()["version"],
        }
        res_grant = client.post(f"/api/v1/customs-abandonment/radars/{radar_id}/grant-extension", json=grant_req)
        assert res_grant.status_code == status.HTTP_200_OK
        assert res_grant.json()["risk_level"] == "NORMAL"

        # 7. POST /recalculate
        res_recalc = client.post("/api/v1/customs-abandonment/recalculate")
        assert res_recalc.status_code == status.HTTP_200_OK
        assert res_recalc.json()["total_evaluated"] >= 1

        # 8. POST /radars/{radar_id}/resolve
        latest_version = client.get(f"/api/v1/customs-abandonment/radars/{radar_id}").json()["version"]
        res_res = client.post(f"/api/v1/customs-abandonment/radars/{radar_id}/resolve?version={latest_version}")
        assert res_res.status_code == status.HTTP_200_OK
        assert res_res.json()["abandonment_status"] == "RESOLVED_RELEASED"
