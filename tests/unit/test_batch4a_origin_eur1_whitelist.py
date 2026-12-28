"""
Comprehensive unit tests for Batch 4 Stage 1 (PR-4A):
- Per-line preferential_status (3-state + legacy NULL -> UNDETERMINED, no country-only auto-exemption)
- Dual with/without exemption duty study & DB-only agreement rates
- Inspection independence from duty exemption
- EUR.1 line coverage (NON_PREFERENTIAL + INCLUDED -> 422 EUR1_NON_PREF_INCLUDED on cert approval only)
- EUR.1 declared weight/value totals compared ONLY against INCLUDED lines
- EU-27 EUR.1 'revised rules' non-blocking warning (EUR1_REVISED_RULES_MISSING)
- CoO invoice matching summary against SupplierInvoiceLine
- Auto expected-exemption SmartTasks on PO & Supplier Invoice save (broker + supplier, idempotent, no auto-send)
- White List factory + brand + item warning (warn only, never blocks)
- coo_certificate_items FK semantics (ON DELETE CASCADE / ON DELETE SET NULL)
- Alembic migration roundtrip (upgrade -> double-upgrade -> CHECK constraints -> downgrade -> re-upgrade)
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from modules.common.errors import CodedHTTPException
from modules.compliance.schemas import PreAcidCheckRequest
from modules.compliance.service import pre_acid_compliance_check
from modules.currencies.model import Currency
from modules.customs_tariff.model import CustomsTariff, PreferentialAgreement
from modules.customs_tariff.schemas import (
    CustomsDutyEstimateRequest,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.tariff_calculation_service import (
    estimate_customs_duty_service,
    estimate_multi_item_customs_duty_service,
)
from modules.document_validity.model import GaftaMemberCountry
from modules.goeic.model import CompanyGoeicRegistration, evaluate_whitelist_item_scope
from modules.import_companies.model import ImportCompany
from modules.import_documentation.certificate_review_service import (
    compare_coo_service,
    create_coo_review_service,
    update_coo_review_service,
)
from modules.import_documentation.coo_items_service import (
    delete_coo_item_service,
    evaluate_coo_items_summary,
    replace_coo_items_service,
    validate_eur1_approval_items,
)
from modules.import_documentation.expected_exemption_service import (
    BROKER_STEP_CODE,
    SUPPLIER_STEP_CODE,
    ensure_expected_exemption_tasks,
    find_matching_exemption_agreement,
    resolve_preferential_status,
)
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    CooCertificateItem,
)
from modules.import_documentation.schemas import (
    COOComparisonRequest,
    CertificateOfOriginReviewCreate,
    CertificateOfOriginReviewUpdate,
    CooCertificateItemPayload,
)
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.purchase_orders.schemas import POLineItemCreate, PurchaseOrderCreate
from modules.purchase_orders.service import PurchaseOrderService
from modules.smart_tasks.model import SmartTask
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.supplier_invoices.schemas import (
    SupplierInvoiceCreate,
    SupplierInvoiceLineCreate,
    SupplierInvoiceLineResponse,
)
from modules.supplier_invoices.service import SupplierInvoicesService
from modules.suppliers.model import Supplier

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_sqlite_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_fk_pragma(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@pytest.fixture
def db_session():
    engine = _make_sqlite_engine()
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_tariff_and_agreement(db, *, hs_code="8536410000", duty="20.00", pref_rate="0.00", origin="DE", requires_inspection=False):
    tariff = CustomsTariff(
        hs_code=hs_code,
        hs_description="Test Relay Tariff Item",
        customs_duty_rate=Decimal(duty),
        vat_rate=Decimal("14.00"),
        schedule_tax_rate=Decimal("0.00"),
        development_fee_rate=Decimal("0.00"),
        import_fee_rate=Decimal("0.00"),
        customs_service_fee_rate=Decimal("1.00"),
        requires_coo=True,
        requires_inspection=requires_inspection,
        subject_to_goeic_inspection=requires_inspection,
        requires_acid=True,
        effective_from=date(2025, 1, 1),
        is_active=True,
    )
    db.add(tariff)
    ag = PreferentialAgreement(
        hs_code=hs_code,
        agreement_name="EU-Egypt Association Agreement",
        reduction_type="fixed_rate" if pref_rate != "0.00" else "full_duty_exemption",
        reduction_percentage=Decimal("1.00") if pref_rate == "0.00" else Decimal("0.00"),
        preferential_duty_rate=Decimal(pref_rate),
        origin_countries=origin,
        required_document="EUR.1",
        effective_from=date(2025, 1, 1),
    )
    db.add(ag)
    db.commit()
    return tariff, ag


def _seed_base_entities(db):
    comp = ImportCompany(
        importer_name="Sorour Import Co",
        address="Cairo",
        country="Egypt",
        importer_id="IMP-B4A-01",
        importer_id_expiry=date(2030, 1, 1),
        vat_id="123456789",
        vat_id_expiry=date(2030, 1, 1),
        registration_number="REG-B4A-01",
        registration_expiry=date(2030, 1, 1),
        white_list_registered=True,
        white_list_expiry=date(2030, 1, 1),
    )
    supp = Supplier(
        supplier_code="SUP-B4A-01",
        company_name="Siemens AG",
        supplier_type="Manufacturer",
        registration_type="VAT Number",
        foreign_exporter_id="EXP-B4A-01",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin, Germany",
        is_active=True,
    )
    inco = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board")
    curr = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    db.add_all([comp, supp, inco, curr])
    db.commit()

    prj = Project(
        project_code="PRJ-B4A-01",
        project_name="Batch 4A Project",
        project_owner="Owner",
        company_id=comp.company_id,
        supplier_id=supp.supplier_id,
        incoterm_id=inco.incoterm_id,
        is_active=True,
    )
    imp_file = ImportFile(
        import_file_code="IF-B4A-2026-001",
        company_id=comp.company_id,
        supplier_id=supp.supplier_id,
        company_name=comp.importer_name,
        supplier_name=supp.company_name,
        incoterm_code="FOB",
        is_active=True,
    )
    db.add_all([prj, imp_file])
    db.commit()
    return comp, supp, inco, curr, prj, imp_file


# ---------------------------------------------------------------------------
# 1. Preferential Status 3-State & No Country-Only Auto-Exemption
# ---------------------------------------------------------------------------

def test_no_country_only_auto_exemption_single_and_multi(db_session):
    _seed_tariff_and_agreement(db_session, hs_code="8536410000", duty="20.00", pref_rate="5.00", origin="DE")

    # Single-item: omitting preferential_status -> UNDETERMINED -> standard 20%
    res_single_undef = estimate_customs_duty_service(
        db_session,
        CustomsDutyEstimateRequest(
            hs_code="8536410000",
            cif_value=Decimal("100000.00"),
            origin_country="DE",
            estimate_date=date(2026, 6, 1),
        ),
    )
    assert res_single_undef.preferential_status == "UNDETERMINED"
    assert res_single_undef.customs_duty_rate == Decimal("20.00")
    assert res_single_undef.import_duty_amount == Decimal("20000.00")
    assert res_single_undef.with_exemption_duty_amount == Decimal("20000.00")
    assert res_single_undef.without_exemption_duty_amount == Decimal("20000.00")
    assert res_single_undef.trade_agreement_applied is None

    # Single-item: explicit PREFERENTIAL -> DB agreement 5%
    res_single_pref = estimate_customs_duty_service(
        db_session,
        CustomsDutyEstimateRequest(
            hs_code="8536410000",
            cif_value=Decimal("100000.00"),
            origin_country="DE",
            preferential_status="PREFERENTIAL",
            estimate_date=date(2026, 6, 1),
        ),
    )
    assert res_single_pref.preferential_status == "PREFERENTIAL"
    assert res_single_pref.customs_duty_rate == Decimal("5.00")
    assert res_single_pref.import_duty_amount == Decimal("5000.00")
    assert res_single_pref.with_exemption_duty_amount == Decimal("5000.00")
    assert res_single_pref.without_exemption_duty_amount == Decimal("20000.00")

    # Multi-item dual study: Line 1 PREFERENTIAL (5%), Line 2 UNDETERMINED (20%), Line 3 NON_PREFERENTIAL (20%)
    multi = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="EGP",
            exchange_rate=Decimal("1.00"),
            cif_declared_total_egp=Decimal("300000.00"),
            estimate_date=date(2026, 6, 1),
            lines=[
                MultiItemCustomsEstimateLine(
                    line_no=1,
                    hs_code="8536410000",
                    value_fc=Decimal("100000.00"),
                    origin_country="DE",
                    preferential_status="PREFERENTIAL",
                ),
                MultiItemCustomsEstimateLine(
                    line_no=2,
                    hs_code="8536410000",
                    value_fc=Decimal("100000.00"),
                    origin_country="DE",
                    preferential_status=None,  # legacy NULL -> UNDETERMINED
                ),
                MultiItemCustomsEstimateLine(
                    line_no=3,
                    hs_code="8536410000",
                    value_fc=Decimal("100000.00"),
                    origin_country="DE",
                    preferential_status="NON_PREFERENTIAL",
                ),
            ],
        ),
    )
    l1, l2, l3 = multi.lines
    assert l1.preferential_status == "PREFERENTIAL"
    assert l1.with_exemption_duty_egp == Decimal("5000.00")
    assert l1.without_exemption_duty_egp == Decimal("20000.00")

    assert l2.preferential_status == "UNDETERMINED"
    assert l2.with_exemption_duty_egp == Decimal("20000.00")
    assert l2.without_exemption_duty_egp == Decimal("20000.00")

    assert l3.preferential_status == "NON_PREFERENTIAL"
    assert l3.with_exemption_duty_egp == Decimal("20000.00")
    assert l3.without_exemption_duty_egp == Decimal("20000.00")

    assert multi.with_exemption_total_duty_egp == Decimal("45000.00")
    assert multi.without_exemption_total_duty_egp == Decimal("60000.00")
    assert multi.exempted_duty_egp == Decimal("15000.00")


def test_inspection_independence_from_exemption(db_session):
    _seed_tariff_and_agreement(
        db_session,
        hs_code="8415820010",
        duty="30.00",
        pref_rate="0.00",
        origin="DE",
        requires_inspection=True,
    )
    res = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="EGP",
            exchange_rate=Decimal("1.00"),
            cif_declared_total_egp=Decimal("50000.00"),
            estimate_date=date(2026, 6, 1),
            lines=[
                MultiItemCustomsEstimateLine(
                    line_no=1,
                    hs_code="8415820010",
                    value_fc=Decimal("50000.00"),
                    origin_country="DE",
                    preferential_status="PREFERENTIAL",
                )
            ],
        ),
    )
    line = res.lines[0]
    assert line.duty_egp == Decimal("0.00")
    assert line.is_exemption_applied is True
    assert line.requires_inspection is True


def test_resolve_preferential_status_helper_and_invoice_compat():
    assert resolve_preferential_status(None, None) == "UNDETERMINED"
    assert resolve_preferential_status(None, True) == "PREFERENTIAL"
    assert resolve_preferential_status(None, False) == "NON_PREFERENTIAL"
    assert resolve_preferential_status("PREFERENTIAL", False) == "PREFERENTIAL"

    now = datetime.now(timezone.utc)
    resp = SupplierInvoiceLineResponse(
        invoice_line_id=1,
        invoice_id=1,
        line_no=1,
        line_kind="GOODS",
        quantity=Decimal("10"),
        uom_code="PCS",
        is_free_of_charge=False,
        is_preferential_origin=None,
        preferential_status=None,
        created_at=now,
        updated_at=now,
    )
    assert resp.effective_preferential_status == "UNDETERMINED"


# ---------------------------------------------------------------------------
# 2. EUR.1 Line Coverage, Totals vs INCLUDED Only, EU-27 Revised Rules & CoO Matching
# ---------------------------------------------------------------------------

def test_eur1_non_pref_included_blocks_approval_only_and_totals_compare_included_only(db_session):
    _comp, _supp, _inco, _curr, _prj, imp_file = _seed_base_entities(db_session)

    # Create draft EUR.1 review session
    review = create_coo_review_service(
        db_session,
        CertificateOfOriginReviewCreate(
            import_file_id=imp_file.import_file_id,
            certificate_type="EUR.1",
            certificate_number="EUR1-2026-001",
            exporter_name="Siemens AG",
            importer_name="Sorour Import Co",
            country_of_origin="DE",
            destination_country="Egypt",
            is_draft=True,
            eur1_revised_rules=False,
        ),
        user="tester",
    )

    # Add 2 lines: one PREFERENTIAL INCLUDED (100kg / 500 EUR), one NON_PREFERENTIAL EXPLICITLY_EXCLUDED (200kg / 900 EUR)
    replace_coo_items_service(
        db_session,
        review.coo_review_id,
        [
            CooCertificateItemPayload(
                hs_code="8536410000",
                origin_country_code="DE",
                inclusion_status="INCLUDED",
                line_preferential_status="PREFERENTIAL",
                line_weight_kg=100.0,
                line_value_fx=500.0,
            ),
            CooCertificateItemPayload(
                hs_code="8536490000",
                origin_country_code="CN",
                inclusion_status="EXPLICITLY_EXCLUDED",
                line_preferential_status="NON_PREFERENTIAL",
                line_weight_kg=200.0,
                line_value_fx=900.0,
            ),
        ],
        declared_total_weight_kg=100.0,
        declared_total_value_fx=Decimal("500.00"),
        declared_currency_code="EUR",
        eur1_revised_rules=False,
        update_header_fields=True,
        user="tester",
    )

    # Totals match INCLUDED ONLY (100kg / 500 EUR) — NO EUR1_TOTALS_MISMATCH warning!
    # EU-27 + eur1_revised_rules=False -> emits EUR1_REVISED_RULES_MISSING warning (non-blocking)
    summary = evaluate_coo_items_summary(db_session, db_session.get(CertificateOfOriginReviewSession, review.coo_review_id))
    assert summary["included_totals"]["weight_kg"] == 100.0
    assert summary["included_totals"]["value_fx"] == 500.0
    warning_codes = [w["code"] for w in summary["warnings"]]
    assert "EUR1_TOTALS_MISMATCH" not in warning_codes
    assert "EUR1_REVISED_RULES_MISSING" in warning_codes
    assert summary["has_blocking_eur1_violation"] is False

    # Now mark a NON_PREFERENTIAL item as INCLUDED -> MUST raise 422 EUR1_NON_PREF_INCLUDED on approval!
    replace_coo_items_service(
        db_session,
        review.coo_review_id,
        [
            CooCertificateItemPayload(
                hs_code="8536490000",
                origin_country_code="CN",
                inclusion_status="INCLUDED",
                line_preferential_status="NON_PREFERENTIAL",
                line_weight_kg=250.0,
                line_value_fx=900.0,
            ),
        ],
        declared_total_weight_kg=100.0,
        declared_total_value_fx=Decimal("500.00"),
        update_header_fields=True,
        user="tester",
    )
    summary_bad = evaluate_coo_items_summary(db_session, db_session.get(CertificateOfOriginReviewSession, review.coo_review_id))
    assert summary_bad["has_blocking_eur1_violation"] is True
    assert "EUR1_TOTALS_MISMATCH" in [w["code"] for w in summary_bad["warnings"]]

    with pytest.raises(CodedHTTPException) as exc:
        update_coo_review_service(
            db_session,
            review.coo_review_id,
            CertificateOfOriginReviewUpdate(is_draft=False, status="Approved"),
            user="tester",
        )
    assert exc.value.status_code == 422
    assert exc.value.code == "EUR1_NON_PREF_INCLUDED"

    # Non-approval save / shipment progression stays unblocked!
    assert imp_file.is_active is True
    assert validate_eur1_approval_items(db_session, review.coo_review_id, "Standard COO") is None


def test_eu27_revised_rules_warning_only_for_eu_origin(db_session):
    _comp, _supp, _inco, _curr, _prj, imp_file = _seed_base_entities(db_session)

    comp_eu = compare_coo_service(
        db_session,
        COOComparisonRequest(
            import_file_id=imp_file.import_file_id,
            certificate_type="EUR.1",
            draft_fields={"country_of_origin": "Germany", "eur1_revised_rules": None},
        ),
    )
    eu_codes = [f.get("code") for f in comp_eu["sequence_findings"]]
    assert "EUR1_REVISED_RULES_MISSING" in eu_codes

    comp_eu_ok = compare_coo_service(
        db_session,
        COOComparisonRequest(
            import_file_id=imp_file.import_file_id,
            certificate_type="EUR.1",
            draft_fields={"country_of_origin": "Germany", "eur1_revised_rules": True},
        ),
    )
    assert "EUR1_REVISED_RULES_MISSING" not in [f.get("code") for f in comp_eu_ok["sequence_findings"]]

    comp_non_eu = compare_coo_service(
        db_session,
        COOComparisonRequest(
            import_file_id=imp_file.import_file_id,
            certificate_type="EUR.1",
            draft_fields={"country_of_origin": "Turkey", "eur1_revised_rules": None},
        ),
    )
    assert "EUR1_REVISED_RULES_MISSING" not in [f.get("code") for f in comp_non_eu["sequence_findings"]]


def test_coo_invoice_matching_summary(db_session):
    _comp, supp, _inco, _curr, _prj, imp_file = _seed_base_entities(db_session)

    inv_svc = SupplierInvoicesService(db_session)
    created_inv = inv_svc.create_invoice(
        SupplierInvoiceCreate(
            supplier_id=supp.supplier_id,
            import_file_id=imp_file.import_file_id,
            invoice_role="FINAL",
            invoice_number="INV-B4A-001",
            currency_code="EUR",
            invoice_date=date(2026, 6, 1),
            lines=[
                SupplierInvoiceLineCreate(
                    line_no=1,
                    line_kind="GOODS",
                    hs_code="8536410000",
                    origin_country_code="DE",
                    quantity=Decimal("10"),
                    uom_code="PCS",
                    unit_price_fx=Decimal("50.00"),
                    preferential_status="PREFERENTIAL",
                ),
                SupplierInvoiceLineCreate(
                    line_no=2,
                    line_kind="GOODS",
                    hs_code="8536490000",
                    origin_country_code="CN",
                    quantity=Decimal("5"),
                    uom_code="PCS",
                    unit_price_fx=Decimal("100.00"),
                    is_preferential_origin=False,
                ),
            ],
        ),
        actor="tester",
    )
    # Verify legacy compat sync on lines
    inv_lines = {
        ln.line_no: ln
        for ln in db_session.query(SupplierInvoiceLine)
        .filter_by(invoice_id=created_inv["invoice_id"])
        .all()
    }
    assert inv_lines[1].is_preferential_origin is True
    assert inv_lines[1].preferential_status == "PREFERENTIAL"
    assert inv_lines[2].preferential_status == "NON_PREFERENTIAL"

    review = create_coo_review_service(
        db_session,
        CertificateOfOriginReviewCreate(
            import_file_id=imp_file.import_file_id,
            certificate_type="Standard COO",
            certificate_number="COO-2026-001",
            exporter_name="Siemens AG",
            importer_name="Sorour Import Co",
            country_of_origin="DE",
            is_draft=True,
        ),
        user="tester",
    )
    res = replace_coo_items_service(
        db_session,
        review.coo_review_id,
        [
            CooCertificateItemPayload(
                invoice_line_id=inv_lines[1].invoice_line_id,
                hs_code="8536410000",
                origin_country_code="IT",  # origin mismatch vs DE
                inclusion_status="INCLUDED",
                line_preferential_status="PREFERENTIAL",
            ),
        ],
        user="tester",
    )
    match = res["summary"]["invoice_matching"]
    assert match["matched_count"] == 1
    assert len(match["unmatched_invoice_lines"]) == 1
    assert len(match["origin_mismatches"]) == 1
    assert match["is_fully_matched"] is False

    # Soft delete item
    item_id = res["items"][0]["id"]
    del_res = delete_coo_item_service(db_session, review.coo_review_id, item_id, user="tester")
    assert del_res["deleted"] is True


# ---------------------------------------------------------------------------
# 3. Auto Expected-Exemption SmartTasks (PO + Invoice, Idempotent, No Auto-Send)
# ---------------------------------------------------------------------------

def test_expected_exemption_tasks_po_and_gafta_idempotent(db_session):
    tariff, _ag = _seed_tariff_and_agreement(db_session, hs_code="8536410000", duty="20.00", pref_rate="0.00", origin="DE")
    comp, supp, inco, curr, prj, imp_file = _seed_base_entities(db_session)

    po_svc = PurchaseOrderService(db_session)
    po = po_svc.create(
        PurchaseOrderCreate(
            po_number="PO-B4A-001",
            country_of_origin="DE",
            project_id=prj.project_id,
            company_id=comp.company_id,
            supplier_id=supp.supplier_id,
            incoterm_id=inco.incoterm_id,
            currency_id=curr.currency_id,
            import_file_id=imp_file.import_file_id,
            order_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            exchange_rate=55.0,
            items=[
                POLineItemCreate(
                    item_code="REL-01",
                    description_en="Relay",
                    country_of_origin="DE",
                    preferential_status="UNDETERMINED",
                    brand_name="Siemens",
                    manufacturer_name="Siemens AG",
                    tariff_id=tariff.tariff_id,
                    quantity=10,
                    unit_price=100.0,
                )
            ],
        ),
        current_user_name="tester",
    )
    assert po.items[0].preferential_status == "UNDETERMINED"
    assert po.items[0].brand_name == "Siemens"
    assert po.items[0].manufacturer_name == "Siemens AG"

    tasks = db_session.query(SmartTask).filter(SmartTask.is_active == True).all()  # noqa: E712
    step_codes = {t.step_code for t in tasks}
    assert BROKER_STEP_CODE in step_codes
    assert SUPPLIER_STEP_CODE in step_codes
    assert len(tasks) == 2
    assert all("no auto-send" in (t.notes or "").lower() for t in tasks)

    # Re-running is strictly idempotent (zero duplicate tasks)
    second = ensure_expected_exemption_tasks(
        db_session,
        ref_type="PO",
        ref_id=po.po_id,
        ref_code=po.po_number,
        import_file_id=imp_file.import_file_id,
        lines=[{"hs_code": "8536410000", "origin_country": "DE"}],
        on_date=date(2026, 6, 1),
        actor="tester",
    )
    assert second == []
    assert db_session.query(SmartTask).filter(SmartTask.is_active == True).count() == 2  # noqa: E712

    # GAFTA member match (status != NOT_APPLIED)
    db_session.add(
        GaftaMemberCountry(
            country_code="JO",
            country_name_ar="الأردن",
            country_name_en="Jordan",
            application_status="APPLIED",
            rule_status="TEMPORARY",
            is_active=True,
        )
    )
    db_session.commit()
    gafta_match = find_matching_exemption_agreement(db_session, "8536410000", "JO", on_date=date(2026, 6, 1))
    assert gafta_match is not None
    assert gafta_match["source"] == "GAFTA"


# ---------------------------------------------------------------------------
# 4. White List Brand + Factory + Item Warning (Warn Only, Never Blocks)
# ---------------------------------------------------------------------------

def test_whitelist_brand_warning_never_blocks(db_session):
    _seed_tariff_and_agreement(
        db_session,
        hs_code="8415820010",
        duty="10.00",
        pref_rate="0.00",
        origin="DE",
        requires_inspection=True,
    )
    comp, _supp, _inco, _curr, _prj, _imp_file = _seed_base_entities(db_session)
    db_session.add(
        CompanyGoeicRegistration(
            company_id=comp.company_id,
            registration_type="WHITE_LIST_770",
            status="ACTIVE",
            approved_brands='["Siemens", "Bosch"]',
            approved_factories_and_origins='[{"factory": "Siemens AG", "country": "DE", "hs_codes": ["8415"]}]',
            approved_hs_codes='["8415"]',
            is_active=True,
        )
    )
    db_session.commit()

    # Pure helper backward compatibility (no brand_name)
    ok_legacy, code_legacy = evaluate_whitelist_item_scope(
        [{"factory": "Siemens AG", "country": "DE", "hs_codes": ["8415"]}],
        "8415820010",
        factory_name="Siemens AG",
        country_of_origin="DE",
    )
    assert ok_legacy is True and code_legacy == "MATCHED"

    # Matching brand
    ok_brand, code_brand = evaluate_whitelist_item_scope(
        [{"factory": "Siemens AG", "country": "DE", "hs_codes": ["8415"]}],
        "8415820010",
        factory_name="Siemens AG",
        country_of_origin="DE",
        brand_name="siemens",
        approved_brands='["Siemens", "Bosch"]',
    )
    assert ok_brand is True and code_brand == "MATCHED"

    # Mismatched brand -> WARNING only, can_issue_acid stays True!
    res = pre_acid_compliance_check(
        db_session,
        PreAcidCheckRequest(
            company_id=comp.company_id,
            hs_codes=["8415820010"],
            country_of_origin="DE",
            manufacturer_name="Siemens AG",
            brand_name="UnknownBrand",
            import_purpose="COMMERCIAL",
        ),
    )
    assert res.can_issue_acid is True
    assert res.overall_status == "WARNING"
    assert res.white_list_benefited is False
    assert any(a.code == "WHITE_LIST_BRAND_MISMATCH" and a.level == "WARNING" for a in res.alerts)


# ---------------------------------------------------------------------------
# 5. coo_certificate_items FK Cascade / Set Null Semantics
# ---------------------------------------------------------------------------

def test_coo_certificate_items_fk_cascade_and_set_null(db_session):
    _comp, supp, inco, curr, prj, imp_file = _seed_base_entities(db_session)
    po = PurchaseOrder(
        po_number="PO-FK-01",
        project_id=prj.project_id,
        company_id=_comp.company_id,
        supplier_id=supp.supplier_id,
        incoterm_id=inco.incoterm_id,
        currency_id=curr.currency_id,
        exchange_rate=50.0,
        status="DRAFT",
    )
    db_session.add(po)
    db_session.flush()
    po_line = POLineItem(po_id=po.po_id, quantity=1, unit_price=10.0, total_price=10.0)
    db_session.add(po_line)
    inv = SupplierInvoice(
        supplier_id=supp.supplier_id,
        import_file_id=imp_file.import_file_id,
        invoice_role="FINAL",
        invoice_number="INV-FK-01",
        normalized_invoice_number="INV-FK-01",
        currency_code="EUR",
    )
    db_session.add(inv)
    db_session.flush()
    inv_line = SupplierInvoiceLine(
        invoice_id=inv.invoice_id,
        line_no=1,
        line_kind="GOODS",
        quantity=Decimal("1"),
        uom_code="PCS",
    )
    db_session.add(inv_line)
    review = CertificateOfOriginReviewSession(
        coo_review_code="COO-FK-01",
        import_file_id=imp_file.import_file_id,
        exporter_name="Exp",
        importer_name="Imp",
        country_of_origin="DE",
    )
    db_session.add(review)
    db_session.flush()
    item = CooCertificateItem(
        coo_review_id=review.coo_review_id,
        po_line_item_id=po_line.item_id,
        invoice_line_id=inv_line.invoice_line_id,
        inclusion_status="INCLUDED",
        line_preferential_status="PREFERENTIAL",
    )
    db_session.add(item)
    db_session.commit()
    item_id = item.id

    # Deleting po_line and inv_line sets FKs to NULL (ON DELETE SET NULL)
    db_session.execute(text("DELETE FROM po_line_items WHERE item_id = :id"), {"id": po_line.item_id})
    db_session.execute(
        text("DELETE FROM supplier_invoice_lines WHERE invoice_line_id = :id"),
        {"id": inv_line.invoice_line_id},
    )
    db_session.commit()
    db_session.expire_all()
    kept = db_session.get(CooCertificateItem, item_id)
    assert kept is not None
    assert kept.po_line_item_id is None
    assert kept.invoice_line_id is None

    # Deleting review session cascades to coo_certificate_items (ON DELETE CASCADE)
    db_session.execute(
        text("DELETE FROM certificate_of_origin_review_sessions WHERE coo_review_id = :id"),
        {"id": review.coo_review_id},
    )
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(CooCertificateItem, item_id) is None


# ---------------------------------------------------------------------------
# 6. Alembic Migration Roundtrip (upgrade -> double -> CHECKs -> downgrade -> re-upgrade)
# ---------------------------------------------------------------------------

def test_alembic_batch4a_roundtrip_and_checks(tmp_path):
    from database.database import Base
    import database.models  # noqa: F401

    db_file = tmp_path / "batch4a_mig.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    engine = create_engine(db_url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    # Stamp at head & verify downgrade -> upgrade -> double-upgrade idempotency
    command.stamp(cfg, "head")
    command.downgrade(cfg, "c9d1e3f5a7b0")
    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        assert "coo_certificate_items" not in insp.get_table_names()
        po_cols = {c["name"] for c in insp.get_columns("po_line_items")}
        assert "preferential_status" not in po_cols
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    try:
        insp = inspect(engine)
        assert "coo_certificate_items" in insp.get_table_names()
        po_cols = {c["name"] for c in insp.get_columns("po_line_items")}
        assert {"preferential_status", "brand_name", "manufacturer_name"}.issubset(po_cols)
        inv_cols = {c["name"] for c in insp.get_columns("supplier_invoice_lines")}
        assert "preferential_status" in inv_cols
        coo_cols = {c["name"] for c in insp.get_columns("certificate_of_origin_review_sessions")}
        assert {"declared_total_weight_kg", "declared_total_value_fx", "declared_currency_code"}.issubset(coo_cols)

        # Verify CHECK constraint rejects invalid inclusion_status
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO coo_certificate_items "
                        "(coo_review_id, inclusion_status, line_preferential_status, is_active, created_at, updated_at) "
                        "VALUES (1, 'BAD_STATUS', 'PREFERENTIAL', 1, '2026-01-01', '2026-01-01')"
                    )
                )
    finally:
        engine.dispose()


def test_review_fixes_lock_cross_file_reunion_and_null_clear(db_session):
    from fastapi import HTTPException
    from modules.import_documentation.coo_items_service import (
        build_coo_invoice_matching_summary,
        build_coo_review_warnings,
        delete_coo_item_service,
        is_eu27_origin,
        replace_coo_items_service,
    )
    from modules.import_documentation.schemas import CooCertificateItemPayload as CooCertificateItemIn

    comp, supp, inco, curr, prj, imp1 = _seed_base_entities(db_session)
    imp2 = ImportFile(
        import_file_code="IF-B4A-2026-002",
        company_id=comp.company_id,
        supplier_id=supp.supplier_id,
        company_name=comp.importer_name,
        supplier_name=supp.company_name,
        incoterm_code="FOB",
        is_active=True,
    )
    db_session.add(imp2)
    db_session.flush()

    inv2 = SupplierInvoice(
        import_file_id=imp2.import_file_id,
        supplier_id=supp.supplier_id,
        invoice_number="INV-OTHER-FILE-01",
        normalized_invoice_number="INV-OTHER-FILE-01",
        invoice_role="COMMERCIAL",
        invoice_date=date(2026, 6, 1),
        currency_code="EUR",
        approval_status="DRAFT",
        is_active=True,
    )
    db_session.add(inv2)
    db_session.flush()
    inv2_line = SupplierInvoiceLine(
        invoice_id=inv2.invoice_id,
        line_no=1,
        hs_code="8536410000",
        line_kind="GOODS",
        quantity=Decimal("1"),
        uom_code="PCS",
    )
    review = CertificateOfOriginReviewSession(
        coo_review_code="COO-FIXES-01",
        import_file_id=imp1.import_file_id,
        certificate_type="EUR.1",
        exporter_name="Exp",
        importer_name="Imp",
        country_of_origin="DE",
        is_draft=True,
        status="Draft",
        declared_total_weight_kg=50.0,
        declared_total_value_fx=Decimal("100.00"),
    )
    db_session.add_all([inv2_line, review])
    db_session.commit()

    # LOW-3: "Reunion" must NOT false-positive as EU-27 via substring "eu"
    assert is_eu27_origin("Reunion", db_session) is False
    assert is_eu27_origin("DE", db_session) is True

    # LOW-1: Empty INCLUDED items with positive declared totals still warn against 0
    w_empty = build_coo_review_warnings(db_session, review, items=[])
    assert any(w["code"] == "EUR1_TOTALS_MISMATCH" and w["field"] == "weight_kg" for w in w_empty)
    assert any(w["code"] == "EUR1_TOTALS_MISMATCH" and w["field"] == "value_fx" for w in w_empty)

    # MEDIUM-1: Cross-file invoice_line_id rejected (422)
    with pytest.raises(HTTPException) as exc_cf:
        replace_coo_items_service(
            db_session,
            review.coo_review_id,
            [
                CooCertificateItemIn(
                    invoice_line_id=inv2_line.invoice_line_id,
                    hs_code="8536410000",
                    inclusion_status="INCLUDED",
                    line_preferential_status="PREFERENTIAL",
                )
            ],
            user="tester",
        )
    assert exc_cf.value.status_code == 422

    # LOW-4: Explicit null clears declared_total_weight_kg when passed in header_fields_set
    res = replace_coo_items_service(
        db_session,
        review.coo_review_id,
        [
            CooCertificateItemIn(
                hs_code="8536410000",
                inclusion_status="INCLUDED",
                line_preferential_status="PREFERENTIAL",
                line_weight_kg=10.0,
            )
        ],
        declared_total_weight_kg=None,
        update_header_fields=True,
        header_fields_set={"declared_total_weight_kg"},
        user="tester",
    )
    db_session.refresh(review)
    assert review.declared_total_weight_kg is None
    item_id = res["items"][0]["id"]

    # LOW-2: Duplicate hs_code matches only one distinct invoice line
    inv1 = SupplierInvoice(
        import_file_id=imp1.import_file_id,
        supplier_id=supp.supplier_id,
        invoice_number="INV-FILE1-01",
        normalized_invoice_number="INV-FILE1-01",
        invoice_role="COMMERCIAL",
        invoice_date=date(2026, 6, 1),
        currency_code="EUR",
        approval_status="DRAFT",
        is_active=True,
    )
    db_session.add(inv1)
    db_session.flush()
    db_session.add(
        SupplierInvoiceLine(
            invoice_id=inv1.invoice_id,
            line_no=1,
            hs_code="8536410000",
            line_kind="GOODS",
            quantity=Decimal("1"),
            uom_code="PCS",
        )
    )
    db_session.commit()
    replace_coo_items_service(
        db_session,
        review.coo_review_id,
        [
            CooCertificateItemIn(hs_code="8536410000", inclusion_status="INCLUDED", line_preferential_status="PREFERENTIAL"),
            CooCertificateItemIn(hs_code="8536410000", inclusion_status="INCLUDED", line_preferential_status="PREFERENTIAL"),
        ],
        user="tester",
    )
    match_sum = build_coo_invoice_matching_summary(db_session, review)
    assert match_sum["matched_count"] == 1
    assert len(match_sum["unmatched_items"]) == 1

    # HIGH-1: Approved/locked review blocks PUT and DELETE with 409 Conflict
    review.is_draft = False
    review.status = "Approved"
    db_session.commit()
    with pytest.raises(HTTPException) as exc_put_lock:
        replace_coo_items_service(db_session, review.coo_review_id, [], user="tester")
    assert exc_put_lock.value.status_code == 409
    with pytest.raises(HTTPException) as exc_del_lock:
        delete_coo_item_service(db_session, review.coo_review_id, item_id, user="tester")
    assert exc_del_lock.value.status_code == 409
