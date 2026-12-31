"""
Unit tests for Batch 5 Stage 1 — D04 Pre-Shipment Inspection & Daily Single-Slot Dedup Alert.

Covers:
1. All 5 D04 rules (`REQUIRED`, `NOT_REQUIRED`, `UNDETERMINED`, strict 4-field whitelist match
   incl. `brand_name`, `NON_PREFERENTIAL`, missing supplier/Decree 43/expired/missing match data).
2. Historical customs precedents NEVER waive Rules 2 or 4 (or missing Decree 43).
3. PO & SupplierInvoice per-line evaluation + independent D08 origin snapshot.
4. Auto-draft `InspectionRequest` with nullable `inspection_body_id`/`inspection_body_name` and dedup.
5. Rescheduling `agreed_inspection_date` requires non-empty `reschedule_reason`, increments
   `reschedule_count`, and logs AuditLog.
6. Future `actual_inspection_date` rejected (422); recording valid date closes `PSI_DAILY_FOLLOWUP`.
7. Daily dedup alert state machine (no daily spam across multiple days, closed on actual date,
   `etd > 45d` warning cleared when `atd` is recorded or gap <= 45d).
8. Alembic roundtrip `e1f3a5b7c9d2` <-> `f2a4b6c8d0e3` (with `configure_logger=False`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect as sa_inspect
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
from database.database import Base
from modules.audit_logs.model import AuditLog
from modules.common.clock import cairo_today
from modules.currencies.model import Currency
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_tariff.model import CustomsTariff
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.inspection_requests import d04_service, validators
from modules.inspection_requests.model import InspectionRequest
from modules.inspection_requests.schemas import InspectionRequestStatusUpdate
from modules.notifications.expiry_checker import ExpiryCheckerService
from modules.notifications.model import SystemNotification
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier
from modules.vendor_quality.inspection_gate import evaluate_d04_line_inspection


REPO_ROOT = Path(__file__).resolve().parents[2]
TODAY = cairo_today()


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        comp = ImportCompany(
            company_id=1,
            importer_name="Test Importer",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-1",
            importer_id_expiry=TODAY + timedelta(days=365),
            vat_id="VAT-1",
            vat_id_expiry=TODAY + timedelta(days=365),
            registration_number="REG-1",
            registration_expiry=TODAY + timedelta(days=365),
            is_active=True,
        )
        inco = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="FOB", is_active=True)
        curr = Currency(currency_id=1, currency_code="USD", currency_name="USD", currency_symbol="$", is_active=True)
        tariff_reg = CustomsTariff(
            tariff_id=1, hs_code="3907.61.00", hs_description="Plastics", customs_duty_rate=5.0, vat_rate=14.0, is_active=True
        )
        tariff_nonreg = CustomsTariff(
            tariff_id=2, hs_code="0501.00.00", hs_description="Raw", customs_duty_rate=0.0, vat_rate=14.0, is_active=True
        )
        session.add_all([comp, inco, curr, tariff_reg, tariff_nonreg])
        session.commit()
        yield session
    finally:
        session.close()


def _make_supplier(db, *, code="SUP-D04", d43=True, d43_exp=None, wl=False, wl_exp=None, industries=None, brands=None, iso=False, iso_exp=None):
    s = Supplier(
        supplier_code=code,
        company_name=f"Supplier {code}",
        supplier_type="Manufacturer",
        registration_type="Direct",
        foreign_exporter_id=f"EXP-{code}",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan",
        registered_decree_43=d43,
        decree_43_expiry=d43_exp,
        white_list_registered=wl,
        white_list_expiry=wl_exp,
        white_list_registered_industries=json.dumps(industries) if industries is not None else None,
        brands=brands,
        has_iso=iso,
        iso_expiry=iso_exp,
        is_active=True,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _make_file(db, code="IMP-D04-001", supplier=None):
    f = ImportFile(
        import_file_code=code,
        company_name="Test Importer",
        supplier_id=supplier.supplier_id if supplier else None,
        supplier_name=supplier.company_name if supplier else "Unknown",
        hs_code="3907.61.00",
        status="Open",
        is_active=True,
    )
    db.add(f)
    db.commit()
    db.refresh(f)
    return f


def test_d04_rule1_non_regulated_not_required(db_session):
    res = evaluate_d04_line_inspection(db_session, hs_code="0501.00.00", supplier=None, reference_date=TODAY)
    assert res.requirement == "NOT_REQUIRED"
    assert res.rule_number == 1
    assert res.is_temporary is True


def test_d04_rule2_decree43_without_whitelist_required_even_with_precedent(db_session):
    sup = _make_supplier(db_session, code="SUP-R2", d43=True, d43_exp=TODAY + timedelta(days=90), wl=False)
    prev_file = _make_file(db_session, code="IMP-PREV-R2", supplier=sup)
    db_session.add(
        CustomsClearanceRecord(
            clearance_code="CLR-PREV-R2",
            import_file_id=prev_file.import_file_id,
            declaration_46_no="DEC-46-OLD",
            declaration_46_date=datetime.now(timezone.utc) - timedelta(days=30),
        )
    )
    db_session.commit()

    res = evaluate_d04_line_inspection(
        db_session, hs_code="3907.61.00", supplier=sup, reference_date=TODAY
    )
    assert res.requirement == "REQUIRED"
    assert res.rule_number == 2
    assert res.reason_code == "NOT_WHITELISTED"


def test_d04_rule3_whitelist_all_4_match_and_valid_iso(db_session):
    sup = _make_supplier(
        db_session,
        code="SUP-R3",
        d43=True,
        d43_exp=TODAY + timedelta(days=180),
        wl=True,
        wl_exp=TODAY + timedelta(days=180),
        industries=[{"factory": "Delta Polymer Factory", "country": "Italy", "hs_codes": ["3907"]}],
        brands=json.dumps(["DeltaBrand", "OtherBrand"]),
        iso=True,
        iso_exp=TODAY + timedelta(days=90),
    )
    res = evaluate_d04_line_inspection(
        db_session,
        hs_code="3907.61.00",
        supplier=sup,
        factory_name="Delta Polymer Factory",
        brand_name="DeltaBrand",
        country_of_origin="IT",
        reference_date=TODAY,
    )
    assert res.requirement == "NOT_REQUIRED"
    assert res.rule_number == 3
    assert res.reason_code == "WHITELIST_MATCHED"


def test_d04_rule4_brand_mismatch_and_non_preferential_required(db_session):
    sup = _make_supplier(
        db_session,
        code="SUP-R4",
        d43=True,
        d43_exp=TODAY + timedelta(days=180),
        wl=True,
        wl_exp=TODAY + timedelta(days=180),
        industries=[{"factory": "Delta Polymer Factory", "country": "Italy", "hs_codes": ["3907"]}],
        brands=json.dumps(["DeltaBrand"]),
        iso=True,
        iso_exp=TODAY + timedelta(days=90),
    )
    # Wrong brand -> REQUIRED (Rule 4)
    res_brand = evaluate_d04_line_inspection(
        db_session,
        hs_code="3907.61.00",
        supplier=sup,
        factory_name="Delta Polymer Factory",
        brand_name="UnlistedBrand",
        country_of_origin="IT",
        reference_date=TODAY,
    )
    assert res_brand.requirement == "REQUIRED"
    assert res_brand.rule_number == 4
    assert res_brand.reason_code == "BRAND_MISMATCH"

    # NON_PREFERENTIAL overrides even matching whitelist -> REQUIRED (Rule 4)
    res_np = evaluate_d04_line_inspection(
        db_session,
        hs_code="3907.61.00",
        supplier=sup,
        factory_name="Delta Polymer Factory",
        brand_name="DeltaBrand",
        country_of_origin="IT",
        preferential_status="NON_PREFERENTIAL",
        reference_date=TODAY,
    )
    assert res_np.requirement == "REQUIRED"
    assert res_np.rule_number == 4
    assert res_np.reason_code == "NON_PREFERENTIAL_ORIGIN"


def test_d04_rule5_undetermined_cases(db_session):
    # Missing supplier
    r1 = evaluate_d04_line_inspection(db_session, hs_code="3907.61.00", supplier=None, reference_date=TODAY)
    assert r1.requirement == "UNDETERMINED"
    assert r1.reason_code == "MISSING_SUPPLIER"

    # Not Decree 43 (precedent cannot waive!)
    sup_no_d43 = _make_supplier(db_session, code="SUP-NOD43", d43=False)
    r2 = evaluate_d04_line_inspection(db_session, hs_code="3907.61.00", supplier=sup_no_d43, reference_date=TODAY)
    assert r2.requirement == "UNDETERMINED"
    assert r2.reason_code == "MISSING_DECREE_43"

    # Expired Decree 43 (past 30-day grace period)
    sup_exp_d43 = _make_supplier(db_session, code="SUP-EXPD43", d43=True, d43_exp=TODAY - timedelta(days=45))
    r3 = evaluate_d04_line_inspection(db_session, hs_code="3907.61.00", supplier=sup_exp_d43, reference_date=TODAY)
    assert r3.requirement == "UNDETERMINED"
    assert r3.reason_code == "EXPIRED_DECREE_43"

    # Missing brand_name on valid whitelist supplier
    sup_wl = _make_supplier(
        db_session,
        code="SUP-MISS",
        d43=True,
        d43_exp=TODAY + timedelta(days=90),
        wl=True,
        wl_exp=TODAY + timedelta(days=90),
        industries=[{"factory": "F1", "country": "IT", "hs_codes": ["3907"]}],
        brands=json.dumps(["B1"]),
    )
    r4 = evaluate_d04_line_inspection(
        db_session, hs_code="3907.61.00", supplier=sup_wl, factory_name="F1", brand_name=None, country_of_origin="IT", reference_date=TODAY
    )
    assert r4.requirement == "UNDETERMINED"
    assert r4.reason_code == "MISSING_MATCH_DATA"
    assert "brand_name" in r4.reason_en

    # Expired ISO
    sup_exp_iso = _make_supplier(
        db_session,
        code="SUP-EXPISO",
        d43=True,
        d43_exp=TODAY + timedelta(days=90),
        wl=True,
        wl_exp=TODAY + timedelta(days=90),
        industries=[{"factory": "F1", "country": "IT", "hs_codes": ["3907"]}],
        brands=json.dumps(["B1"]),
        iso=True,
        iso_exp=TODAY - timedelta(days=5),
    )
    r5 = evaluate_d04_line_inspection(
        db_session, hs_code="3907.61.00", supplier=sup_exp_iso, factory_name="F1", brand_name="B1", country_of_origin="IT", reference_date=TODAY
    )
    assert r5.requirement == "UNDETERMINED"
    assert r5.reason_code == "EXPIRED_ISO"


def test_d04_auto_draft_po_invoice_and_dedup(db_session):
    sup = _make_supplier(db_session, code="SUP-AUTO", d43=True, d43_exp=TODAY + timedelta(days=90), wl=False)
    imp = _make_file(db_session, code="IMP-AUTO-1", supplier=sup)
    proj = Project(
        project_id=1, project_name="P", project_code="P1", project_owner="O",
        company_id=1, supplier_id=sup.supplier_id, incoterm_id=1, is_active=True,
    )
    db_session.add(proj)
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-D04-1", import_file_id=imp.import_file_id, project_id=1, company_id=1,
        supplier_id=sup.supplier_id, incoterm_id=1, currency_id=1, country_of_origin="CN", is_active=True,
    )
    db_session.add(po)
    db_session.flush()
    db_session.add(
        POLineItem(
            po_id=po.po_id, tariff_id=1, country_of_origin="CN", brand_name="X", manufacturer_name="F",
            quantity=10, unit_of_measure="PCS", unit_price=5, total_price=50,
        )
    )
    db_session.add(
        POLineItem(
            po_id=po.po_id, tariff_id=2, country_of_origin="CN",
            quantity=5, unit_of_measure="PCS", unit_price=2, total_price=10,
        )
    )
    db_session.commit()

    res1 = d04_service.evaluate_po_lines_d04(db_session, po, reference_date=TODAY, actor="tester")
    db_session.commit()
    assert res1["counts"]["REQUIRED"] == 1
    assert res1["counts"]["NOT_REQUIRED"] == 1
    assert res1["auto_draft_request_id"] is not None

    draft = db_session.query(InspectionRequest).filter_by(request_id=res1["auto_draft_request_id"]).one()
    assert draft.status == "Draft"
    assert draft.auto_created is True
    assert draft.inspection_body_id is None
    assert draft.inspection_body_name is None

    # Independent origin snapshot stored on PO lines
    lines = sorted(po.line_items, key=lambda x: x.tariff_id)
    assert lines[0].inspection_requirement == "REQUIRED"
    assert lines[0].origin_requirement_snapshot == "COO"
    assert lines[1].inspection_requirement == "NOT_REQUIRED"
    assert lines[1].origin_requirement_snapshot == "COO"

    # Re-evaluating or evaluating an invoice on the same file does NOT duplicate Draft request
    inv = SupplierInvoice(
        supplier_id=sup.supplier_id, import_file_id=imp.import_file_id, invoice_role="COMMERCIAL",
        invoice_number="INV-D04-1", normalized_invoice_number="INVD041", currency_code="USD", is_active=True,
    )
    db_session.add(inv)
    db_session.flush()
    db_session.add(
        SupplierInvoiceLine(
            invoice_id=inv.invoice_id, line_no=1, hs_code="3907.61.00", origin_country_code="CN",
            brand_name="X", factory_name="F", quantity=10, uom_code="PCS",
        )
    )
    db_session.commit()
    res_inv = d04_service.evaluate_invoice_lines_d04(db_session, inv, reference_date=TODAY, actor="tester")
    db_session.commit()
    assert res_inv["counts"]["REQUIRED"] == 1
    assert res_inv["auto_draft_request_id"] is None
    assert db_session.query(InspectionRequest).filter_by(import_file_id=imp.import_file_id).count() == 1


def test_d04_reschedule_and_actual_date_rules(db_session):
    sup = _make_supplier(db_session, code="SUP-DATE", d43=True, d43_exp=TODAY + timedelta(days=90))
    imp = _make_file(db_session, code="IMP-DATE-1", supplier=sup)
    req = d04_service.ensure_auto_draft_inspection_request(
        db_session, imp.import_file_id, required_hs_codes=["3907.61.00"], supplier=sup, actor="tester"
    )
    db_session.commit()

    # Empty reason -> 422
    with pytest.raises(HTTPException) as exc:
        d04_service.reschedule_agreed_inspection_date(db_session, req.request_id, TODAY + timedelta(days=5), "   ", actor="ops")
    assert exc.value.status_code == 422

    # Valid reschedule increments count & writes AuditLog
    r1 = d04_service.reschedule_agreed_inspection_date(
        db_session, req.request_id, TODAY + timedelta(days=5), "Factory delay", actor="ops", expected_version=req.version
    )
    assert r1.agreed_inspection_date == TODAY + timedelta(days=5)
    assert r1.reschedule_count == 1
    assert db_session.query(AuditLog).filter_by(entity_type="InspectionRequest", action="RESCHEDULE_AGREED_DATE").count() == 1

    # Future actual date -> 422 (both direct helper and status validator)
    with pytest.raises(HTTPException) as exc_fut:
        d04_service.record_actual_inspection_date(db_session, req.request_id, TODAY + timedelta(days=1), actor="ops", today=TODAY)
    assert exc_fut.value.status_code == 422

    with pytest.raises(HTTPException) as exc_val:
        validators.validate_status_transition(
            validators.STATUS_SCHEDULED,
            validators.STATUS_COMPLETED,
            InspectionRequestStatusUpdate(status=validators.STATUS_COMPLETED, actual_inspection_date=TODAY + timedelta(days=2)),
        )
    assert exc_val.value.status_code == 422


def test_d04_daily_single_slot_dedup_alert_state_machine(db_session):
    sup = _make_supplier(db_session, code="SUP-ALRT", d43=True, d43_exp=TODAY + timedelta(days=90))
    imp = _make_file(db_session, code="IMP-ALRT-1", supplier=sup)
    req = d04_service.ensure_auto_draft_inspection_request(
        db_session, imp.import_file_id, required_hs_codes=["3907.61.00"], supplier=sup, actor="tester"
    )
    booking = ShipmentBooking(
        booking_code="BK-D04-1",
        import_file_id=imp.import_file_id,
        etd=datetime.combine(TODAY + timedelta(days=60), datetime.min.time()),
        atd=None,
        is_active=True,
    )
    db_session.add(booking)
    db_session.commit()

    checker = ExpiryCheckerService(db_session)

    # State 1 across 3 consecutive days: strictly 1 unread row per role (2 roles total, NO spam)
    for offset in (0, 1, 2):
        checker._check_preshipment_inspection_daily_alerts(today=TODAY + timedelta(days=offset))
    unread = db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).all()
    assert len(unread) == 2
    assert {n.target_role for n in unread} == {"OPERATIONS_MANAGER", "LOGISTICS_OPERATOR"}
    assert all(n.msg_code == "NOTIF_PSI_SET_AGREED_DATE" for n in unread)
    assert all(n.msg_params["alert_date"] == (TODAY + timedelta(days=2)).isoformat() for n in unread)

    # State 2: agreed date reached -> updates in-place (still 2 rows total)
    req.agreed_inspection_date = TODAY
    db_session.commit()
    checker._check_preshipment_inspection_daily_alerts(today=TODAY)
    unread2 = db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).all()
    assert len(unread2) == 2
    assert all(n.msg_code == "NOTIF_PSI_CONFIRM_INSPECTION" for n in unread2)

    # State 3 + 4: record actual date -> closes PSI_DAILY_FOLLOWUP, emits PSI_ETD_OVER_45D (60d gap > 45d)
    d04_service.record_actual_inspection_date(db_session, req.request_id, TODAY, actor="ops", today=TODAY, expected_version=req.version)
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).count() == 0

    checker._check_preshipment_inspection_daily_alerts(today=TODAY)
    warns = db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_ETD_OVER_45D", is_read=False
    ).all()
    assert len(warns) == 2
    assert all(w.msg_code == "NOTIF_PSI_ETD_OVER_45D" for w in warns)

    # Recording ATD clears PSI_ETD_OVER_45D
    booking.atd = datetime.combine(TODAY + timedelta(days=1), datetime.min.time())
    db_session.commit()
    checker._check_preshipment_inspection_daily_alerts(today=TODAY + timedelta(days=1))
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_ETD_OVER_45D", is_read=False
    ).count() == 0


def test_batch5a_alembic_roundtrip(tmp_path):
    db_file = tmp_path / "batch5a_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False

    command.stamp(cfg, "head")
    command.downgrade(cfg, "e1f3a5b7c9d2")

    eng_down = create_engine(f"sqlite:///{db_file.as_posix()}")
    insp = sa_inspect(eng_down)
    assert "agreed_inspection_date" not in {c["name"] for c in insp.get_columns("inspection_requests")}
    assert "inspection_requirement" not in {c["name"] for c in insp.get_columns("po_line_items")}
    assert "brand_name" in {c["name"] for c in insp.get_columns("po_line_items")}  # preserved from PR-4A!
    assert "inspection_requirement" not in {c["name"] for c in insp.get_columns("supplier_invoice_lines")}
    assert "loading_arrival_at" not in {c["name"] for c in insp.get_columns("inland_transport_bookings")}
    body_col_down = {c["name"]: c for c in insp.get_columns("inspection_requests")}["inspection_body_id"]
    assert body_col_down["nullable"] is False
    eng_down.dispose()

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")  # double-upgrade idempotency

    eng_up = create_engine(f"sqlite:///{db_file.as_posix()}")
    insp_up = sa_inspect(eng_up)
    body_col_up = {c["name"]: c for c in insp_up.get_columns("inspection_requests")}["inspection_body_id"]
    assert body_col_up["nullable"] is True
    assert "agreed_inspection_date" in {c["name"] for c in insp_up.get_columns("inspection_requests")}
    assert "auto_created" in {c["name"] for c in insp_up.get_columns("inspection_requests")}
    assert "inspection_requirement" in {c["name"] for c in insp_up.get_columns("po_line_items")}
    assert "origin_requirement_snapshot" in {c["name"] for c in insp_up.get_columns("po_line_items")}
    assert "brand_name" in {c["name"] for c in insp_up.get_columns("supplier_invoice_lines")}
    assert "waiting_term_status" in {c["name"] for c in insp_up.get_columns("inland_transport_bookings")}
    eng_up.dispose()


def test_d04_soft_deleted_file_no_alerts_and_no_autodraft(db_session):
    sup = _make_supplier(db_session, code="SUP-DEL", d43=True, d43_exp=TODAY + timedelta(days=90), wl=False)
    imp = _make_file(db_session, code="IMP-DEL-1", supplier=sup)
    # Create request while active, then soft-delete the file
    req = d04_service.ensure_auto_draft_inspection_request(
        db_session, imp.import_file_id, required_hs_codes=["3907.61.00"], supplier=sup, actor="tester"
    )
    assert req is not None
    imp.is_active = False
    db_session.commit()

    # Soft-deleted file must emit 0 daily alerts
    checker = ExpiryCheckerService(db_session)
    emitted = checker._check_preshipment_inspection_daily_alerts(today=TODAY)
    assert emitted == []
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id
    ).count() == 0

    # Soft-deleted file with no active request must NOT auto-draft a new one
    imp2 = _make_file(db_session, code="IMP-DEL-2", supplier=sup)
    imp2.is_active = False
    db_session.commit()
    assert d04_service.ensure_auto_draft_inspection_request(
        db_session, imp2.import_file_id, required_hs_codes=["3907.61.00"], supplier=sup, actor="tester"
    ) is None


def test_d04_evaluate_import_file_skips_cancelled_and_closed_pos(db_session):
    sup = _make_supplier(db_session, code="SUP-SKIP", d43=True, d43_exp=TODAY + timedelta(days=90), wl=False)
    imp = _make_file(db_session, code="IMP-SKIP-1", supplier=sup)
    db_session.add(
        Project(
            project_id=2, project_name="P2", project_code="P2", project_owner="O",
            company_id=1, supplier_id=sup.supplier_id, incoterm_id=1, is_active=True,
        )
    )
    db_session.commit()
    for idx, st in enumerate(("OPEN", "CANCELLED", "CLOSED"), start=1):
        po = PurchaseOrder(
            po_number=f"PO-SKIP-{idx}", import_file_id=imp.import_file_id, project_id=2, company_id=1,
            supplier_id=sup.supplier_id, incoterm_id=1, currency_id=1, status=st, is_active=True,
        )
        db_session.add(po)
        db_session.flush()
        db_session.add(
            POLineItem(
                po_id=po.po_id, tariff_id=1, country_of_origin="CN",
                brand_name="X", manufacturer_name="F", quantity=1, unit_of_measure="PCS", unit_price=10, total_price=10,
            )
        )
    db_session.commit()

    res = d04_service.evaluate_import_file_d04(db_session, imp.import_file_id, reference_date=TODAY, actor="ops")
    assert res["pos_evaluated"] == 1
    assert res["lines_evaluated"] == 1


def test_d04_certificate_issued_rejects_future_issue_date_when_actual_unset():
    with pytest.raises(HTTPException) as exc:
        validators.validate_status_transition(
            validators.STATUS_COMPLETED,
            validators.STATUS_CERTIFICATE_ISSUED,
            InspectionRequestStatusUpdate(
                status=validators.STATUS_CERTIFICATE_ISSUED,
                certificate_number="COC-FUT-1",
                certificate_issue_date=TODAY + timedelta(days=2),
            ),
            current_actual_date=None,
        )
    assert exc.value.status_code == 422

    # Allowed if actual_inspection_date was already recorded on the request
    validators.validate_status_transition(
        validators.STATUS_COMPLETED,
        validators.STATUS_CERTIFICATE_ISSUED,
        InspectionRequestStatusUpdate(
            status=validators.STATUS_CERTIFICATE_ISSUED,
            certificate_number="COC-OK-1",
            certificate_issue_date=TODAY + timedelta(days=2),
        ),
        current_actual_date=TODAY,
    )


def test_d04_rule3_incomplete_whitelist_entry_is_undetermined(db_session):
    for label, entry in (
        ("blank_country", {"factory": "F1", "country": "", "hs_codes": ["3907"]}),
        ("blank_factory", {"factory": "", "country": "IT", "hs_codes": ["3907"]}),
        ("blank_hs", {"factory": "F1", "country": "IT", "hs_codes": []}),
    ):
        sup = _make_supplier(
            db_session,
            code=f"SUP-INC-{label}",
            d43=True,
            d43_exp=TODAY + timedelta(days=90),
            wl=True,
            wl_exp=TODAY + timedelta(days=90),
            industries=[entry],
            brands=json.dumps(["B1"]),
        )
        res = evaluate_d04_line_inspection(
            db_session,
            hs_code="3907.61.00",
            supplier=sup,
            factory_name="F1",
            brand_name="B1",
            country_of_origin="IT",
            reference_date=TODAY,
        )
        assert res.requirement == "UNDETERMINED", label
        assert res.reason_code == "INCOMPLETE_WHITELIST_ENTRY", label


def test_d04_update_service_audit_and_atomic_validation(db_session):
    from modules.inspection_requests import service as ir_service
    from modules.inspection_requests.schemas import InspectionRequestUpdate

    sup = _make_supplier(db_session, code="SUP-UPD", d43=True, d43_exp=TODAY + timedelta(days=90))
    imp = _make_file(db_session, code="IMP-UPD-1", supplier=sup)
    req = d04_service.ensure_auto_draft_inspection_request(
        db_session, imp.import_file_id, required_hs_codes=["3907.61.00"], supplier=sup, actor="tester"
    )
    db_session.commit()

    # Seed an active daily alert
    ExpiryCheckerService(db_session)._check_preshipment_inspection_daily_alerts(today=TODAY)
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).count() == 2

    # Failing validation (missing reschedule_reason) must NOT close alerts
    with pytest.raises(HTTPException) as exc:
        ir_service.update_inspection_request_service(
            db_session,
            req.request_id,
            InspectionRequestUpdate(
                actual_inspection_date=TODAY,
                agreed_inspection_date=TODAY + timedelta(days=3),
            ),
            user="ops",
        )
    assert exc.value.status_code == 422
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).count() == 2

    # Valid update with reschedule_reason closes alerts and logs AuditLog
    updated = ir_service.update_inspection_request_service(
        db_session,
        req.request_id,
        InspectionRequestUpdate(
            actual_inspection_date=TODAY,
            agreed_inspection_date=TODAY + timedelta(days=3),
            reschedule_reason="Confirmed with factory",
            version=req.version,
        ),
        user="ops",
    )
    assert updated.reschedule_count == 1
    assert db_session.query(SystemNotification).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, category="PSI_DAILY_FOLLOWUP", is_read=False
    ).count() == 0
    assert db_session.query(AuditLog).filter_by(
        entity_type="InspectionRequest", entity_id=req.request_id, action="RESCHEDULE_AGREED_DATE"
    ).count() == 1
