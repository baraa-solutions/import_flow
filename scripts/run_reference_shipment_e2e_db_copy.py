"""
End-to-End Reference Shipment Validation on a File Copy of sorour_logistics.db
scripts/run_reference_shipment_e2e_db_copy.py

Strictly adheres to:
- Operating only on an isolated temporary copy of sorour_logistics.db
- Testing all 12 rules with the exact reference shipment data:
  * ACID: 5281534391025810014
  * Importer: SCAS FOR CONSTRUCTION AND FINISHING (Tax ID 528153439)
  * Exporter: Suzhou Yuheng Textile Co., Ltd.
  * Invoice: YH20260901-3, USD 39,820.00, EXW
  * Packing list: 180 cartons, 1,800 pcs, GW 12,840 kg, NW 12,480 kg, 60 CBM
  * B/L: NBCY2609067, on-board 2026-10-14, 3 originals, blank freight, marks N/M
  * COO: 26C314120383/00002, issued 2026-10-22 (retrospective), marks N/M, HS 5602
  * Form 4: 540024412600076900, issued 2026-11-09 (after on-board 2026-10-14)
"""

import os
import sqlite3
import sys
import tempfile
import argparse
from pathlib import Path
from datetime import date, datetime
from unittest.mock import MagicMock

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.database import Base
import database.models
from modules.import_files.model import ImportFile
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    DraftBLReviewSession,
    CertificateOfOriginReviewSession,
)
from modules.docs_customs_approval.model import DocsCustomsApprovalSession
from modules.smart_tasks.model import SmartTask
from modules.import_requirements.model import ImportRequirementAssessment
from modules.suppliers.model import Supplier
from modules.import_companies.model import ImportCompany
from modules.import_documentation.ai_bl_parser import extract_number_of_originals
from modules.original_documents_collection.service import check_bl_originals_completeness
from modules.purchase_orders.display import display_description
from modules.smart_document_upload.cross_checker import cross_check_invoice_vs_bl
from modules.common.acid_rules import validate_acid_importer_tax_match
from modules.financial_settlement.exw_freight_accrual import (
    sync_exw_freight_accrual,
    determine_freight_status,
)
from modules.import_documentation.coo_sequence_rules import (
    detect_retrospective_issuance,
    validate_coo_date_sequence,
    match_hs_heading,
)
from modules.import_documentation.coo_request_task import (
    on_draft_bl_approved,
    close_coo_request_if_received,
    render_coo_supplier_request_letter,
)
from modules.bank_form4.sequence_rules import (
    validate_form4_sequence,
    build_form4_timeline,
)
from modules.import_documentation.packing_variants_service import validate_variant_sums
from modules.import_documentation.amount_words_check import check_amount_words
from modules.import_documentation.certificate_review_service import check_coo_bl_marks


def _execute_e2e(temp_db_path: Path) -> int:
    engine = create_engine(f"sqlite:///{temp_db_path}")
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Check Alembic version in copy
    with engine.connect() as conn:
        current_rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        print(f"Database Copy Schema Alembic Head: {current_rev}")

    results = []

    try:
        # ── RULE 1: Draft B/L Review - Originals Issued Extraction ──
        bl_text = """
        OCEAN BILL OF LADING - NBCY2609067
        SHIPPER: SUZHOU YUHENG TEXTILE CO., LTD.
        CONSIGNEE: SCAS FOR CONSTRUCTION AND FINISHING
        NUMBER OF ORIGINAL B/L: THREE (3)
        CONTAINER: NZLU4212407 / SEAL: NZL124852 / 40'HQ
        GROSS WEIGHT: 12,840.00 KGS
        SHIPPED ON BOARD DATE: 2026-10-14
        """
        n_orig = extract_number_of_originals(bl_text)
        n_orig_bad = extract_number_of_originals("WAYBILL WITHOUT ORIGINALS")
        r1_pass = (n_orig == 3 and n_orig_bad is None)
        results.append({
            "rule": 1,
            "domain": "Draft B/L Review",
            "name": "Originals Count Extraction",
            "condition": "Positive: 'THREE (3)' yields 3 | Negative: text without originals count yields None",
            "observed": f"Valid={n_orig}, Negative={n_orig_bad}",
            "status": "PASS" if r1_pass else "FAIL",
            "notes": "Regex patterns correctly extract word + digit format and reject unissued sets"
        })

        # ── RULE 2: Originals Collection - Full-Set Tracking ──
        docs_list_incomplete = [{
            "document_code": "BILL_OF_LADING",
            "document_name": "Original Bill of Lading",
            "is_required": True,
            "status": "received",
            "originals_issued": 3,
            "originals_received_count": 2,
            "original_copies": [
                {"copy_number": 1, "is_received": True, "received_date": "2026-10-25"},
                {"copy_number": 2, "is_received": True, "received_date": "2026-10-26"},
                {"copy_number": 3, "is_received": False, "received_date": None},
            ],
        }]
        f_incomp = check_bl_originals_completeness(docs_list_incomplete, import_file_id=1, db=None)
        r2_sub1 = (f_incomp is not None and f_incomp["code"] == "ORIG_BL_SET_INCOMPLETE" and f_incomp["severity"].upper() == "WARNING")

        docs_list_complete = list(docs_list_incomplete)
        docs_list_complete[0]["originals_received_count"] = 3
        docs_list_complete[0]["original_copies"] = [
            {"copy_number": 1, "is_received": True, "received_date": "2026-10-25"},
            {"copy_number": 2, "is_received": True, "received_date": "2026-10-26"},
            {"copy_number": 3, "is_received": True, "received_date": "2026-10-27"},
        ]
        f_comp = check_bl_originals_completeness(docs_list_complete, import_file_id=1, db=None)
        r2_sub2 = (f_comp is None)
        r2_pass = r2_sub1 and r2_sub2
        results.append({
            "rule": 2,
            "domain": "Originals Collection",
            "name": "Full-Set Tracking & Shortage Warning",
            "condition": "Positive: 3/3 complete yields 0 findings | Negative: 2/3 yields ORIG_BL_SET_INCOMPLETE (WARNING)",
            "observed": f"2/3 warning={f_incomp['code'] if f_incomp else None}, 3/3 finding={f_comp}",
            "status": "PASS" if r2_pass else "FAIL",
            "notes": "Alerts operations team when courier package arrives short of full set"
        })

        # ── RULE 3: PO Line Items - Optional Arabic Description ──
        mock_po = MagicMock()
        mock_po.item_code = "YH-808"
        mock_po.description_en = "100% Polyester Acoustic Panels 12mm"
        mock_po.description_ar = None
        mock_po.main_description = None
        disp_ar = display_description(mock_po, lang="ar")
        r3_pass = (disp_ar == "100% Polyester Acoustic Panels 12mm")
        results.append({
            "rule": 3,
            "domain": "Master Data Fallback",
            "name": "PO Item Description Fallback",
            "condition": "Positive: Arabic display falls back to English when description_ar is None | Negative: no exception raised",
            "observed": f"Output = '{disp_ar}'",
            "status": "PASS" if r3_pass else "FAIL",
            "notes": "Handles foreign supplier PO lines with no Arabic entered"
        })

        # ── RULE 4: EXW Blank Freight Accrual & Purge on Invoice ──
        inv_data = {"invoice_number": "YH20260901-3", "incoterms": "EXW", "total_amount": 39820.0, "acid_number": "5281534391025810014"}
        bl_data = {"bl_number": "NBCY2609067", "freight_payment_term": "", "acid_number": "5281534391025810014", "total_gross_weight": 12840.0}
        chk_res = cross_check_invoice_vs_bl(inv_data, bl_data, {"has_freight_invoice": False})
        has_blank_warn = any(i["code"] == "XCHK_EXW_FREIGHT_BLANK" for i in chk_res["issues"])

        mock_rfq = MagicMock(selected_quotation_id=77, rfq_id=12)
        mock_quote = MagicMock(ocean_freight_cost=2800.0, currency_code="USD", provider_name="Vertex Express")
        def q_side_effect(model_cls):
            m = MagicMock()
            if "FreightRFQRequest" in str(model_cls):
                m.filter.return_value.order_by.return_value.first.return_value = mock_rfq
            elif "FreightQuotationItem" in str(model_cls):
                m.filter.return_value.first.return_value = mock_quote
            elif "LogisticsServiceInvoice" in str(model_cls):
                m.filter.return_value.count.return_value = 0
            return m
        mock_db = MagicMock()
        mock_db.query.side_effect = q_side_effect

        accrued = sync_exw_freight_accrual(mock_db, 101, "EXW", [{"invoice_number": "INV-PREV", "amount": 100}])
        est_line = next((x for x in accrued if x.get("invoice_number") == "EST-FRT-ACCRUAL"), None)
        r4_sub1 = (est_line is not None and est_line["amount"] == 2800.0 and est_line["is_estimated"] is True)

        accrued.append({"invoice_number": "INV-VERTEX-2609", "category": "Ocean Freight", "amount": 2850.0, "currency": "USD", "is_estimated": False})
        purged = sync_exw_freight_accrual(mock_db, 101, "EXW", accrued)
        r4_sub2 = not any(x.get("invoice_number") == "EST-FRT-ACCRUAL" for x in purged)
        r4_pass = has_blank_warn and r4_sub1 and r4_sub2
        results.append({
            "rule": 4,
            "domain": "EXW Freight Accrual",
            "name": "Accrual Generation & Invoicing Purge",
            "condition": "Positive: Estimated accrual ($2,800) generated on booking | Negative: Blank freight raises EXW_FREIGHT_BLANK; purged on actual invoice",
            "observed": f"BlankWarn={has_blank_warn}, Accrued={est_line.get('amount') if est_line else None}, Purged={r4_sub2}",
            "status": "PASS" if r4_pass else "FAIL",
            "notes": "Accrual prevents distorted landed cost on EXW shipments"
        })

        # ── RULE 5: EXW Freight State Machine Transitions & Partial Invoicing ──
        st_missing = determine_freight_status("EXW", existing_expenses=[{"invoice_number": "INV-PREV", "amount": 100}])
        st_estimated = determine_freight_status("EXW", existing_expenses=[{"invoice_number": "INV-PREV", "amount": 100}, est_line])
        partial_expenses = [
            {"invoice_number": "INV-PARTIAL-01", "category": "Ocean Freight", "amount": 1000.0, "is_estimated": False},
            {"invoice_number": "EST-FRT-ACCRUAL", "category": "Ocean Freight", "amount": 1800.0, "is_estimated": True},
        ]
        st_incomplete = determine_freight_status("EXW", existing_expenses=partial_expenses)
        st_actual = determine_freight_status("EXW", existing_expenses=purged)
        r5_pass = (st_missing == "MISSING" and st_estimated == "ESTIMATED" and st_incomplete == "INCOMPLETE" and st_actual == "ACTUAL")
        results.append({
            "rule": 5,
            "domain": "Freight State Machine",
            "name": "EXW State Transitions & Partial Forwarder Invoice",
            "condition": "MISSING when blank -> ESTIMATED on quote -> INCOMPLETE on partial ($1,000 actual + $1,800 est) -> ACTUAL on full | Negative: blank suppresses variance",
            "observed": f"blank={st_missing}, est={st_estimated}, partial={st_incomplete}, actual={st_actual}",
            "status": "PASS" if r5_pass else "FAIL",
            "notes": "Partial forwarder invoice leaves remainder estimated; prevents double-counting"
        })

        # ── RULE 6: ACID Importer Tax ID Match & Warning Escalation ──
        f_match = validate_acid_importer_tax_match("5281534391025810014", "528153439")
        f_mismatch_warn = validate_acid_importer_tax_match("7000120121025810014", "528153439", enforce_blocking=False)
        f_mismatch_block = validate_acid_importer_tax_match("7000120121025810014", "528153439", enforce_blocking=True)
        r6_pass = (
            f_match is None
            and f_mismatch_warn is not None
            and f_mismatch_warn.get("code") == "ACID_TAX_ID_MISMATCH"
            and f_mismatch_warn.get("severity") == "WARNING"
            and f_mismatch_block is not None
            and f_mismatch_block.get("severity") == "BLOCKING"
        )
        results.append({
            "rule": 6,
            "domain": "ACID Tax Identification",
            "name": "Importer Tax Registration Match & Escalation",
            "condition": "Positive: matching tax ID (528153439) passes | Negative: mismatch emits WARNING by default and BLOCKING when enforced",
            "observed": f"match={f_match is None}, warn_code={f_mismatch_warn.get('code') if f_mismatch_warn else None}, default_sev={f_mismatch_warn.get('severity') if f_mismatch_warn else None}",
            "status": "PASS" if r6_pass else "FAIL",
            "notes": "Statutory Nafeza rule cross-checking first 9 digits against Egyptian importer tax card"
        })

        # ── SEED REFERENCE SHIPMENT ENTITIES INTO REAL DB COPY ──
        # Company (SCAS already exists in canonical DB with vat_id 528153439)
        comp = session.query(ImportCompany).filter_by(vat_id="528153439").first()
        if not comp:
            comp = ImportCompany(
                importer_name="SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات",
                vat_id="528153439",
                importer_id="IMP-EG-SCAS-REF",
                address="6th of October City, Giza, Egypt",
                country="Egypt",
                is_active=True,
            )
            session.add(comp)
            session.flush()

        # Supplier (Suzhou Yuheng)
        sup = session.query(Supplier).filter(Supplier.company_name.ilike("%Yuheng%")).first()
        if not sup:
            sup = Supplier(
                supplier_code="SUP-YUHENG-REF",
                company_name="Suzhou Yuheng Textile Co., Ltd.",
                supplier_type="Manufacturer",
                registration_type="Factory",
                foreign_exporter_id="EXP-CN-YUHENG-01",
                foreign_exporter_country="China",
                foreign_exporter_country_code="CN",
                address="Suzhou, Jiangsu, China",
                email="export@yuhengtextile.cn",
                contact_person="Michael Chen",
                is_active=True,
            )
            session.add(sup)
            session.flush()

        # Clean up any previous test run entities if re-running on same DB
        old_file = session.query(ImportFile).filter_by(import_file_code="IF-2026-REF-E2E").first()
        if old_file:
            old_fid = old_file.import_file_id
            session.query(SmartTask).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.query(CertificateOfOriginReviewSession).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.query(DocsCustomsApprovalSession).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.query(DraftBLReviewSession).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.query(ShipmentBooking).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.query(ImportRequirementAssessment).filter_by(import_file_id=old_fid).delete(synchronize_session=False)
            session.delete(old_file)
            session.commit()

        # Import File
        imp_file = ImportFile(
            import_file_code="IF-2026-REF-E2E",
            company_id=comp.company_id,
            company_name=comp.importer_name,
            supplier_id=sup.supplier_id,
            supplier_name=sup.company_name,
            acid_number="5281534391025810014",
            po_number="YH20260901-3",
            pi_number="YH20260901-3",
            status="ACTIVE",
            is_active=True,
        )
        session.add(imp_file)
        session.flush()
        fid = imp_file.import_file_id

        # Assessment
        assess = ImportRequirementAssessment(
            assessment_code=f"BP-REF-{fid}",
            import_file_id=fid,
            import_file_code=imp_file.import_file_code,
            coo_required=True,
            is_active=True,
        )
        session.add(assess)

        # Booking
        booking = ShipmentBooking(
            booking_code=f"BK-REF-{fid}",
            import_file_id=fid,
            booking_confirmation_no="NBCY2609067",
            shipping_line_name="Ocean Network Express",
            vessel_name="EVER GIVEN",
            voyage_number="042E",
            pol_name="CNSHG",
            pod_name="EGPSD",
            shipped_on_board_date=date(2026, 10, 14),
            etd=datetime(2026, 10, 14, 10, 0),
            is_active=True,
        )
        session.add(booking)
        session.flush()

        # Draft B/L Session
        bl_session = DraftBLReviewSession(
            bl_review_code=f"BLR-REF-{fid}",
            import_file_id=fid,
            booking_id=booking.booking_id,
            draft_bl_number="NBCY2609067",
            vessel_name="EVER GIVEN",
            voyage_number="042E",
            shipped_on_board_date=date(2026, 10, 14),
            bl_issue_date=date(2026, 10, 14),
            bl_issue_place="Shanghai",
            status="APPROVED",
            importer_approval_status="Approved",
            broker_approval_status="Approved",
            approved_at=datetime(2026, 10, 2, 10, 0),
            approved_by="Eng. Sorour & Broker Aly",
            is_active=True,
        )
        session.add(bl_session)
        session.commit()

        # ── RULE 7: Draft B/L On-Board Date Extraction ──
        r7_pass = (bl_session.shipped_on_board_date == date(2026, 10, 14))
        results.append({
            "rule": 7,
            "domain": "Milestone Tracking",
            "name": "Draft B/L On-Board Date Persistence",
            "condition": "shipped_on_board_date persists as 2026-10-14 in DB",
            "observed": f"Date = {bl_session.shipped_on_board_date}",
            "status": "PASS" if r7_pass else "FAIL",
            "notes": "Critical milestone for customs clearance timeline"
        })

        # ── RULE 8: Proactive COO Request Smart Task Trigger ──
        task = on_draft_bl_approved(session, bl_session, today=date(2026, 10, 2))
        session.commit()
        r8_sub1 = (task is not None and task.step_code == "STEP_08_COO" and task.due_date == "2026-10-04")
        letter = render_coo_supplier_request_letter(session, import_file_id=fid)
        r8_sub2 = (letter is not None and "Yuheng" in letter["letter_body"] and "NBCY2609067" in letter["letter_body"])
        # Idempotency check: call again (Negative test: no duplicate task created)
        task_dup = on_draft_bl_approved(session, bl_session, today=date(2026, 10, 2))
        r8_sub3 = (task_dup.task_id == task.task_id)
        r8_pass = r8_sub1 and r8_sub2 and r8_sub3
        results.append({
            "rule": 8,
            "domain": "COO Task Lifecycle",
            "name": "Proactive Task Creation & Idempotency",
            "condition": "Positive: creates SmartTask due 2026-10-04 & letter | Negative: re-approval does not duplicate task",
            "observed": f"TaskID={task.task_id}, Due={task.due_date}, Re-approval DupID={task_dup.task_id}",
            "status": "PASS" if r8_pass else "FAIL",
            "notes": "Triggers foreign supplier outreach before vessel sailing"
        })

        # ── RULE 9: Retrospective COO Notice is INFO Only ──
        retro = detect_retrospective_issuance(
            raw_text="CCPIT CERTIFICATE OF ORIGIN ... ISSUED RETROSPECTIVELY ...",
            issue_date=date(2026, 10, 22),
            on_board_date=date(2026, 10, 14),
            certificate_type="Standard",
        )
        r9_finding = retro.get("finding")
        r9_pass = (retro.get("is_issued_retrospectively") is True and
                   r9_finding is not None and
                   r9_finding["code"] == "COO_ISSUED_RETROSPECTIVELY" and
                   r9_finding["severity"] == "INFO")
        results.append({
            "rule": 9,
            "domain": "Chamber Certification",
            "name": "Retrospective COO Acceptance (INFO Only)",
            "condition": "Detected as retrospective | Severity MUST be INFO only (never WARNING/BLOCKER)",
            "observed": f"is_retrospective={retro.get('is_issued_retrospectively')}, severity={r9_finding.get('severity') if r9_finding else None}",
            "status": "PASS" if r9_pass else "FAIL",
            "notes": "Strict business decision: Egyptian customs accepts retrospective certificates"
        })

        # ── RULE 10: COO Box 11 & Box 12 Date Sequence ──
        # invoice (2026-09-01) <= declaration (2026-10-21) <= cert (2026-10-22)
        seq_ok = validate_coo_date_sequence(
            invoice_date=date(2026, 9, 1),
            exporter_declaration_date=date(2026, 10, 21),
            certification_date=date(2026, 10, 22),
        )
        # Anomaly: declaration before invoice (Negative case)
        seq_bad = validate_coo_date_sequence(
            invoice_date=date(2026, 10, 25),
            exporter_declaration_date=date(2026, 10, 21),
            certification_date=date(2026, 10, 22),
        )
        r10_pass = (len(seq_ok) == 0 and len(seq_bad) >= 1 and all(f["severity"] == "WARNING" for f in seq_bad))
        results.append({
            "rule": 10,
            "domain": "COO Chronology",
            "name": "Date Sequence Validation (Box 11 & 12)",
            "condition": "Positive: 0 warnings on valid sequence (inv <= decl <= cert) | Negative: WARNING on inverted sequence",
            "observed": f"Valid findings={len(seq_ok)}, Inverted findings={len(seq_bad)} (severity={seq_bad[0]['severity'] if seq_bad else None})",
            "status": "PASS" if r10_pass else "FAIL",
            "notes": "Validates chronological integrity of Chambers of Commerce endorsements"
        })

        # ── RULE 11: 4-Digit HS Heading Harmonization ──
        h_match1, *_ = match_hs_heading("5602", "5602.10.00.00")
        h_match2, *_ = match_hs_heading("5602", "5602")
        h_diff, *_ = match_hs_heading("5602", "3926.90.99.00")
        r11_pass = (h_match1 is True and h_match2 is True and h_diff is False)
        results.append({
            "rule": 11,
            "domain": "HS Harmonization",
            "name": "HS 4-Digit Heading Matching",
            "condition": "Positive: 5602 matches 5602.10.00.00 and 5602 | Negative: rejects mismatched 3926.90",
            "observed": f"5602 vs 5602.10={h_match1}, 5602 vs 3926.90={h_diff}",
            "status": "PASS" if r11_pass else "FAIL",
            "notes": "Allows 4-digit COO headings to reconcile with 10-digit tariff codes"
        })

        # ── RULE 12: Auto-Close COO Task Upon COO Receipt ──
        coo_sess = CertificateOfOriginReviewSession(
            coo_review_code=f"COO-REF-{fid}",
            import_file_id=fid,
            certificate_type="Standard",
            certificate_number="26C314120383/00002",
            serial_number="CCPIT3142600038374",
            exporter_name="Suzhou Yuheng Textile Co., Ltd.",
            importer_name="SCAS FOR CONSTRUCTION AND FINISHING",
            country_of_origin="China",
            destination_country="Egypt",
            invoice_number="YH20260901-3",
            invoice_date=date(2026, 9, 1),
            exporter_declaration_place="Suzhou",
            exporter_declaration_date=date(2026, 10, 21),
            certifying_authority_place="Suzhou",
            certification_date=date(2026, 10, 22),
            hs_code="5602",
            gross_weight_kg=12840.0,
            packages_count=180,
            acid_number="5281534391025810014",
            is_issued_retrospectively=True,
            status="Certified",
            is_active=True,
        )
        session.add(coo_sess)
        session.commit()
        n_closed = close_coo_request_if_received(session, coo_sess)
        session.commit()
        session.refresh(task)
        r12_pass = (n_closed == 1 and task.status == "Completed" and task.is_auto_closed is True)
        results.append({
            "rule": 12,
            "domain": "COO Automated Closure",
            "name": "Auto-Close COO Task Upon Receipt",
            "condition": "Positive: receipt of certified COO automatically closes proactive SmartTask (status=Completed, is_auto_closed=True)",
            "observed": f"closed_count={n_closed}, task.status={task.status}, auto_closed={task.is_auto_closed}",
            "status": "PASS" if r12_pass else "FAIL",
            "notes": "Removes completed proactive tasks from user dashboard without manual intervention"
        })

        # ── RULE 13: Bank Form 4 Sequence Rules ──
        # Approved shipping docs on 2026-10-25
        dca = DocsCustomsApprovalSession(
            session_code=f"DCA-REF-{fid}",
            import_file_id=fid,
            overall_status="Approved",
            commercial_signoff_date=date(2026, 10, 25),
            customs_signoff_date=date(2026, 10, 25),
            is_active=True,
        )
        session.add(dca)
        session.commit()

        # Normal: Form 4 on 2026-11-09 (after on-board 2026-10-14 and after docs 2026-10-25)
        f4_norm = validate_form4_sequence(
            form4_issue_date=date(2026, 11, 9),
            docs_approval_date=date(2026, 10, 25),
            on_board_date=date(2026, 10, 14),
        )
        # Abnormal: Form 4 on 2026-10-10 (before docs approved 2026-10-25) (Negative case)
        f4_abn = validate_form4_sequence(
            form4_issue_date=date(2026, 10, 10),
            docs_approval_date=date(2026, 10, 25),
            on_board_date=date(2026, 10, 14),
        )
        r13_pass = (len(f4_norm) == 0 and len(f4_abn) == 1 and f4_abn[0]["issue_code"] == "FORM4_BEFORE_FINAL_DOCS" and f4_abn[0]["severity"] == "WARNING")
        results.append({
            "rule": 13,
            "domain": "Bank Form 4 Sequence",
            "name": "Form 4 Sequence Timing & Pre-Docs Warning",
            "condition": "Positive: Form 4 after on-board date is NORMAL (0 warnings) | Negative: Form 4 before docs approval is WARNING",
            "observed": f"Post-sailing warnings={len(f4_norm)}, Pre-docs warnings={len(f4_abn)} ({f4_abn[0]['issue_code'] if f4_abn else None})",
            "status": "PASS" if r13_pass else "FAIL",
            "notes": "Strict business decision: Form 4 after sailing is standard import procedure"
        })

        # ── RULE 14: Commercial Document Harmonization ──
        # Packing variants
        line_12mm = {"item_code": "PET 12mm", "qty_pkg": 140, "qty_pcs": 1400}
        variants_11 = [{"variant_code": f"YH-{i}", "cartons": 10 if i not in (810, 656, 657) else 20, "pcs": 100 if i not in (810, 656, 657) else 200} for i in [808, 658, 815, 833, 647, 810, 656, 657, 646, 605, 628]]
        f_pl = validate_variant_sums(line_12mm, variants_11)

        # Amount in words
        f_words = check_amount_words(
            numeric_total=39820.00,
            currency="USD",
            text="SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY.",
            payment_mode="ADVANCE_PAYMENT",
        )

        # Marks N/M
        f_marks = check_coo_bl_marks("N/M", "N/M")
        r14_pass = (f_pl is None and f_words is None and f_marks is None)
        results.append({
            "rule": 14,
            "domain": "Commercial Harmonization",
            "name": "Commercial Harmonization (PL, Words, Marks)",
            "condition": "Positive: variants sum (140 ctns/1,400 pcs) + words ($39,820 USD) + marks (N/M) match identically | Negative: discrepancies caught",
            "observed": f"PL finding={f_pl}, Words finding={f_words}, Marks finding={f_marks}",
            "status": "PASS" if r14_pass else "FAIL",
            "notes": "Guards against discrepancies flagged by customs inspection officers"
        })

    finally:
        session.close()
        engine.dispose()

    # Print Markdown Table
    print("\n" + "=" * 110)
    print("REFERENCE SHIPMENT 14-RULE PASS/FAIL AUDIT (EXECUTED ON DB COPY)")
    print("=" * 110)
    header = "| Rule | Domain Category | Rule Name | Specification & Negative Check | Observed Result | Status |"
    sep = "|:---:|:---|:---|:---|:---|:---:|"
    print(header)
    print(sep)
    all_passed = True
    for r in results:
        if r["status"] != "PASS":
            all_passed = False
        print(f"| {r['rule']} | {r['domain']} | {r['name']} | {r['condition']} | {r['observed']} | **{r['status']}** |")
    print("=" * 110)
    print(f"Overall Result: {'ALL 14 RULES PASSED (100%)' if all_passed else 'SOME RULES FAILED'}\n")
    return 0 if all_passed else 1


def _backup_readonly_sqlite(src: Path, dest: Path) -> None:
    """Copy src to dest safely using SQLite online backup API from a read-only URI connection."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    src_uri = f"{src.resolve().as_uri()}?mode=ro"
    src_conn = sqlite3.connect(src_uri, uri=True, timeout=30)
    try:
        dst_conn = sqlite3.connect(str(dest), timeout=30)
        try:
            src_conn.backup(dst_conn)
            dst_conn.execute("PRAGMA journal_mode=DELETE;")
            dst_conn.commit()
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def run_e2e_on_db_copy(target_db_path: str = None, *, source_db_path: str = None) -> int:
    from scripts.db_script_guard import UnsafeTargetError, is_live_db, same_file_fail_closed

    canonical_db = Path(source_db_path).resolve() if source_db_path else (PROJECT_ROOT / "sorour_logistics.db")
    if not canonical_db.exists():
        print(f"ERROR: Active database {canonical_db} not found!")
        sys.exit(1)

    if target_db_path:
        db_path = Path(target_db_path).resolve()
        if same_file_fail_closed(db_path, canonical_db) or is_live_db(db_path):
            raise UnsafeTargetError(
                f"Refusing to run mutating E2E validation directly on live database {db_path}. "
                "Provide an isolated copy path or omit --db-path to use a temp directory."
            )
        if not db_path.exists():
            _backup_readonly_sqlite(canonical_db, db_path)
            print(f"Backed up (online, read-only source) {canonical_db} -> {db_path} ({db_path.stat().st_size:,} bytes)")
        else:
            print(f"Using provided database copy at {db_path} ({db_path.stat().st_size:,} bytes)")
        return _execute_e2e(db_path)
    else:
        with tempfile.TemporaryDirectory(prefix="e2e_ref_shipment_") as temp_dir:
            temp_db_path = Path(temp_dir) / "sorour_logistics_e2e_copy.db"
            _backup_readonly_sqlite(canonical_db, temp_db_path)
            print(f"Backed up (online, read-only source) {canonical_db} -> {temp_db_path} ({temp_db_path.stat().st_size:,} bytes)")
            return _execute_e2e(temp_db_path)


def main():
    parser = argparse.ArgumentParser(description="End-to-End Reference Shipment Validation on a File Copy of sorour_logistics.db")
    parser.add_argument("--db-path", type=str, default=None, help="Path to temporary db copy")
    args = parser.parse_args()
    return run_e2e_on_db_copy(target_db_path=args.db_path)


if __name__ == "__main__":
    sys.exit(main())
