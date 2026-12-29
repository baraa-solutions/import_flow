"""
Unit tests for Batch 2 Stage 3 (PR-2C / D03):
SWIFT Gross / Bank Fees / Net Received, OUR/SHA/BEN, :33B/:71A/:71F/:71G,
Form 4 gross vs supplier ledger net, separate bank commission line, Alembic migration, and RBAC.
"""
from datetime import date
import os
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4.validators import evaluate_form4_value_match
from modules.currencies.model import Currency, ExchangeRate
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_approval.schemas import (
    PaymentRequestCreate,
    PaymentRequestUpdate,
    SmartSwiftExtractRequest,
    SwiftReconciliationRequest,
)
from modules.financial_approval import service as fa_service
from modules.financial_approval.swift_file_extractor import normalize_swift_ocr_text
from modules.financial_approval.swift_mt103_parser import (
    extract_swift_fields_breakdown,
    match_swift_against_payment_request,
    parse_swift_mt103_text,
)
from modules.financial_settlement.service import aggregate_shipment_invoices_service
from modules.import_companies.model import ImportCompany
from modules.import_documentation.banking_document_service import get_file_invoice_swift_comparison
from modules.import_files.model import ImportFile
from modules.suppliers import ledger_service as ls
from modules.users.model import Role, User


REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    seed_rbac(session)

    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    session.add_all([usd, eur, egp])
    session.commit()
    session.refresh(usd)
    session.refresh(eur)

    session.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=date.today(),
            commercial_rate=50.0,
            customs_rate=50.0,
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            effective_date=date.today(),
            commercial_rate=55.0,
            customs_rate=55.0,
            is_active=True,
        ),
    ])

    company = ImportCompany(
        importer_name="D03 Test Imports",
        vat_id="200183044",
        registration_number="998877",
        address="Cairo",
        country="Egypt",
        importer_id="100200300",
        importer_id_expiry=date(2029, 1, 1),
        vat_id_expiry=date(2029, 1, 1),
        registration_expiry=date(2029, 1, 1),
    )
    session.add(company)
    session.commit()
    session.refresh(company)

    imp = ImportFile(
        import_file_code="IMP-2026-D03-01",
        custom_file_number="FILE-D03-01",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=1,
        supplier_name="D03 Supplier Ltd",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        file_opening_date=date.today(),
        invoices_data=[
            {
                "invoice_no": "INV-D03-001",
                "invoice_date": date.today().isoformat(),
                "amount": 10000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }
        ],
        is_active=True,
    )
    session.add(imp)
    session.commit()
    session.refresh(imp)

    try:
        yield session, imp
    finally:
        session.close()
        engine.dispose()


def _create_approved_payment(db, imp=None, *, amount=10000.0, charge_bearer="OUR"):
    created = fa_service.create_payment_request_service(
        db,
        PaymentRequestCreate(
            title="D03 Supplier Transfer",
            import_file_id=imp.import_file_id if imp else None,
            supplier_name="D03 Supplier Ltd",
            requested_amount=amount,
            currency_code="USD",
            exchange_rate=50.0,
            due_date=date.today(),
            request_date=date.today(),
            charge_bearer=charge_bearer,
        ),
        current_user_name="finance_maker",
    )
    return fa_service.approve_payment_request_service(
        db, created.payment_id, current_user_name="finance_approver"
    )


# ── 1. MT103 parser tests (:33B, :71A, multiple :71F, :71G, no silent SHA) ─────

class TestMt103D03Parser:
    @pytest.mark.parametrize("bearer", ["OUR", "SHA", "BEN"])
    def test_parses_valid_71a_values(self, bearer):
        raw = f""":20:FT/D03/{bearer}
:32A:261228USD10000,00
:33B:USD10000,00
:71A:{bearer}
"""
        parsed = parse_swift_mt103_text(raw)
        assert parsed["charge_details"] == bearer
        assert parsed["swift_charge_bearer"] == bearer
        assert parsed["charge_bearer_ocr_confidence"] >= 0.9
        assert parsed["charge_bearer_needs_review"] is False

    def test_missing_71a_never_defaults_to_sha(self):
        raw = """:20:FT/D03/MISSING71A
:32A:261228USD10000,00
:59:/1234567890
SUPPLIER NAME
"""
        parsed = parse_swift_mt103_text(raw)
        assert parsed["charge_details"] is None
        assert parsed["swift_charge_bearer"] is None
        assert parsed["charge_bearer_ocr_confidence"] == 0.0
        assert parsed["charge_bearer_needs_review"] is True

        breakdown = extract_swift_fields_breakdown(raw)
        f71a = next(f for f in breakdown["fields"] if f["field_key"] == "charge_details")
        assert f71a["parsed_value"] == ""
        assert f71a["confidence_score"] == 0.0

    def test_unrecognized_71a_returns_none_and_needs_review(self):
        raw = """:20:FT/D03/BAD71A
:32A:261228USD10000,00
:71A:XYZ
"""
        parsed = parse_swift_mt103_text(raw)
        assert parsed["charge_details"] is None
        assert parsed["swift_charge_bearer"] is None
        assert parsed["charge_bearer_ocr_confidence"] == 0.0
        assert parsed["charge_bearer_needs_review"] is True

    def test_parses_33b_multiple_71f_summed_and_71g_with_ocr_typos(self):
        raw = """
:20:FT/D03/FEES01
:32A:261228USD9950,00
:B3B:U5D10000,00
:71A:SHA
:7IF:U5D25,00
:71F:USD15,50
:71F:USD9,50
:7IG:E0R12,00
"""
        normalized = normalize_swift_ocr_text(raw)
        parsed = parse_swift_mt103_text(normalized)

        assert parsed["instructed_currency"] == "USD"
        assert parsed["instructed_amount"] == 10000.0
        assert parsed["sender_charges_currency"] == "USD"
        assert parsed["sender_charges_amount"] == 50.0  # 25 + 15.5 + 9.5
        assert len(parsed["sender_charges_items"]) == 3
        assert parsed["receiver_charges_currency"] == "EUR"
        assert parsed["receiver_charges_amount"] == 12.0

        breakdown = extract_swift_fields_breakdown(normalized)
        by_key = {f["field_key"]: f for f in breakdown["fields"]}
        assert by_key["instructed_amount"]["parsed_value"] == "10000.0"
        assert by_key["sender_charges_amount"]["parsed_value"] == "50.0"
        assert by_key["receiver_charges_amount"]["parsed_value"] == "12.0"

    def test_71f_and_71g_bearer_direction_flags_and_labels(self):
        # Valid OUR with :71G: -> no contradiction review flag
        raw_our = ":20:FT/OUR/OK\n:32A:261228USD10025,00\n:33B:USD10000,00\n:71A:OUR\n:71G:USD25,00\n"
        parsed_our = parse_swift_mt103_text(raw_our)
        assert parsed_our["charge_details"] == "OUR"
        assert parsed_our["receiver_charges_amount"] == 25.0
        assert parsed_our["charge_bearer_needs_review"] is False

        # Contradictory OUR with :71F: -> flagged for review
        raw_our_71f = ":20:FT/OUR/BAD\n:32A:261228USD9975,00\n:33B:USD10000,00\n:71A:OUR\n:71F:USD25,00\n"
        parsed_our_71f = parse_swift_mt103_text(raw_our_71f)
        assert parsed_our_71f["charge_details"] == "OUR"
        assert parsed_our_71f["charge_bearer_needs_review"] is True

        # Contradictory SHA/BEN with :71G: -> flagged for review
        for bearer in ("SHA", "BEN"):
            raw_bad = f":20:FT/{bearer}/BAD\n:32A:261228USD10025,00\n:33B:USD10000,00\n:71A:{bearer}\n:71G:USD25,00\n"
            parsed_bad = parse_swift_mt103_text(raw_bad)
            assert parsed_bad["charge_details"] == bearer
            assert parsed_bad["charge_bearer_needs_review"] is True

        # Breakdown labels must accurately reflect MT103 direction (71F deducted from transfer; 71G due from sender)
        breakdown = extract_swift_fields_breakdown(raw_our)
        by_key = {f["field_key"]: f for f in breakdown["fields"]}
        assert "المستفيد" not in by_key["receiver_charges_amount"]["label_ar"]
        assert "المرسل" in by_key["receiver_charges_amount"]["label_ar"]
        assert "المخصومة" in by_key["sender_charges_amount"]["label_ar"]

    def test_match_detects_charge_bearer_mismatch(self):
        raw = """:20:FT/D03/MISMATCH
:32A:261228USD10000,00
:59:/9999999999
D03 Supplier Ltd
:71A:BEN
"""
        parsed = parse_swift_mt103_text(raw)

        class Req:
            payment_id = 1
            payment_code = "PAY-1"
            title = "Test"
            requested_amount = 10000.0
            currency_code = "USD"
            supplier_name = "D03 Supplier Ltd"
            beneficiary_name = "D03 Supplier Ltd"
            swift_code = ""
            iban_account_no = ""
            charge_bearer = "OUR"

        res = match_swift_against_payment_request(parsed, Req())
        assert res["charge_bearer_matching"]["requested_charge_bearer"] == "OUR"
        assert res["charge_bearer_matching"]["swift_charge_bearer"] == "BEN"
        assert res["charge_bearer_matching"]["mismatch"] is True
        assert res["charge_bearer_matching"]["is_matched"] is False


# ── 2. Service validation, auto-computation, mismatch & variance reason ───────

class TestPaymentReconciliationD03:
    def test_rejects_invalid_charge_bearer_with_coded_422(self, db):
        session, imp = db
        with pytest.raises(HTTPException) as exc:
            _create_approved_payment(session, imp, charge_bearer="INVALID")
        assert exc.value.status_code == 422
        assert exc.value.detail["code"] == "FA_INVALID_CHARGE_BEARER"

        pay = _create_approved_payment(session, imp, charge_bearer="OUR")
        with pytest.raises(HTTPException) as exc2:
            fa_service.reconcile_swift_service(
                session,
                pay.payment_id,
                SwiftReconciliationRequest(
                    swift_reference_no="SWF-BAD-BEARER",
                    swift_receipt_date=date.today(),
                    swift_transferred_amount=10000.0,
                    swift_transferred_currency="USD",
                    swift_charge_bearer="FOO",
                ),
            )
        assert exc2.value.status_code == 422
        assert exc2.value.detail["code"] == "FA_INVALID_CHARGE_BEARER"

    def test_gross_fee_net_auto_compute_and_validation(self, db):
        session, imp = db
        pay = _create_approved_payment(session, imp, charge_bearer="OUR")

        # Net > gross rejected
        with pytest.raises(HTTPException) as exc:
            fa_service.reconcile_swift_service(
                session,
                pay.payment_id,
                SwiftReconciliationRequest(
                    swift_reference_no="SWF-INVALID-NET",
                    swift_receipt_date=date.today(),
                    swift_transferred_amount=10000.0,
                    swift_transferred_currency="USD",
                    gross_transferred_amount=10000.0,
                    net_received_amount=10050.0,
                    variance_reason_code="FEE",
                ),
            )
        assert exc.value.status_code == 422
        assert exc.value.detail["code"] == "FA_SWIFT_FEE_AMOUNT_INVALID"

        # Gross + supplier_deducted_fee -> auto-computes net_received_amount
        reconciled = fa_service.reconcile_swift_service(
            session,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-D03-001",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10000.0,
                swift_transferred_currency="USD",
                swift_charge_bearer="SHA",  # differs from requested OUR -> mismatch True
                gross_transferred_amount=10000.0,
                supplier_deducted_fee_amount=50.0,
                our_bank_commission_amount=25.0,
                our_bank_commission_currency="USD",
                variance_reason_code="CORRESPONDENT_FEE",
                variance_reason_notes="USD 50 deducted by intermediary bank",
            ),
            current_user_name="finance_approver",
        )
        assert reconciled.status == "Paid"
        assert reconciled.charge_bearer == "OUR"
        assert reconciled.swift_charge_bearer == "SHA"
        assert reconciled.charge_bearer_mismatch is True
        assert reconciled.gross_transferred_amount == 10000.0
        assert reconciled.supplier_deducted_fee_amount == 50.0
        assert reconciled.net_received_amount == 9950.0
        assert reconciled.our_bank_commission_amount == 25.0
        assert reconciled.our_bank_commission_egp == 1250.0  # 25 * 50

    def test_variance_reason_enforced_and_accepts_code_or_notes(self, db):
        session, _ = db
        p1 = _create_approved_payment(session, amount=10000.0)
        with pytest.raises(HTTPException) as exc:
            fa_service.reconcile_swift_service(
                session,
                p1.payment_id,
                SwiftReconciliationRequest(
                    swift_reference_no="SWF-NOREASON-1",
                    swift_receipt_date=date.today(),
                    swift_transferred_amount=9950.0,
                    swift_transferred_currency="USD",
                ),
            )
        assert exc.value.status_code == 422
        assert exc.value.detail["code"] == "FA_SWIFT_VARIANCE_REASON_REQUIRED"

        # Accepted with variance_reason_code alone
        r1 = fa_service.reconcile_swift_service(
            session,
            p1.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-WITHCODE-1",
                swift_receipt_date=date.today(),
                swift_transferred_amount=9950.0,
                swift_transferred_currency="USD",
                variance_reason_code="BANK_FEE",
            ),
        )
        assert r1.status == "Paid"

        # Accepted with swift_reconciliation_notes alone
        p2 = _create_approved_payment(session, amount=10000.0)
        r2 = fa_service.reconcile_swift_service(
            session,
            p2.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-WITHNOTE-2",
                swift_receipt_date=date.today(),
                swift_transferred_amount=9950.0,
                swift_transferred_currency="USD",
                swift_reconciliation_notes="50 USD fee deducted",
            ),
        )
        assert r2.status == "Paid"

        # Gross != net requires a reason even when gross == requested_amount
        p3 = _create_approved_payment(session, amount=10000.0)
        with pytest.raises(HTTPException) as exc3:
            fa_service.reconcile_swift_service(
                session,
                p3.payment_id,
                SwiftReconciliationRequest(
                    swift_reference_no="SWF-GN-NOREASON-3",
                    swift_receipt_date=date.today(),
                    swift_transferred_amount=10000.0,
                    swift_transferred_currency="USD",
                    gross_transferred_amount=10000.0,
                    supplier_deducted_fee_amount=30.0,
                ),
            )
        assert exc3.value.status_code == 422
        assert exc3.value.detail["code"] == "FA_SWIFT_VARIANCE_REASON_REQUIRED"

    def test_swift_batch_surfaces_d03_fields(self, db):
        session, _ = db
        raw = """:20:FT/BATCH/D03
:32A:261228USD9975,00
:33B:USD10000,00
:59:/1234567890
D03 Supplier Ltd
:71F:USD15,00
:71F:USD10,00
:71G:EUR5,00
"""
        batch = fa_service.extract_swift_for_review_service(session, raw, "mt103.txt", "Text File")
        assert batch.swift_charge_bearer is None
        assert batch.charge_bearer_needs_review is True
        assert batch.charge_bearer_ocr_confidence == 0.0
        assert batch.instructed_amount == 10000.0
        assert batch.instructed_currency == "USD"
        assert batch.sender_charges_amount == 25.0
        assert batch.sender_charges_currency == "USD"
        assert batch.receiver_charges_amount == 5.0
        assert batch.receiver_charges_currency == "EUR"

    def test_reconcile_batch_our_sha_ben_71f_71g_direction_no_double_deduction(self, db):
        from modules.financial_approval.schemas import SwiftBatchConfirmRequest, SwiftBatchReconcileRequest

        session, imp = db
        yymmdd = date.today().strftime("%y%m%d")

        def _confirm_and_reconcile(raw_mt103: str, filename: str, *, requested_bearer: str, amount: float = 10000.0):
            pay = _create_approved_payment(session, imp, amount=amount, charge_bearer=requested_bearer)
            batch = fa_service.extract_swift_for_review_service(session, raw_mt103, filename, "Text File")
            fa_service.confirm_swift_batch_review_service(
                session, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
            )
            return fa_service.reconcile_reviewed_batch_service(
                session,
                batch.batch_id,
                SwiftBatchReconcileRequest(payment_id=pay.payment_id, auto_execute=True),
                acting_user="finance_approver",
            )

        # 1. OUR with :71G: (receiver's bank charges due from sender -> our_bank_commission, NOT deducted from supplier)
        raw_our_71g = (
            ":20:FT/D03/OUR71G\n"
            f":32A:{yymmdd}USD10025,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71G:USD25,00\n"
        )
        r_our = _confirm_and_reconcile(raw_our_71g, "our_71g.txt", requested_bearer="OUR")
        assert r_our.swift_charge_bearer == "OUR"
        assert r_our.charge_bearer_needs_review is False
        assert r_our.gross_transferred_amount == 10000.0
        assert r_our.supplier_deducted_fee_amount == 0.0
        assert r_our.net_received_amount == 10000.0
        assert r_our.our_bank_commission_amount == 25.0
        assert r_our.our_bank_commission_currency == "USD"
        assert r_our.our_bank_commission_egp == 1250.0

        # 2. OUR with contradictory :71F: (SWIFT Rule C7 violation -> NOT booked as our_bank_commission; flagged)
        raw_our_71f = (
            ":20:FT/D03/OUR71F\n"
            f":32A:{yymmdd}USD9975,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71F:USD25,00\n"
        )
        r_our_bad = _confirm_and_reconcile(raw_our_71f, "our_71f.txt", requested_bearer="OUR")
        assert r_our_bad.swift_charge_bearer == "OUR"
        assert r_our_bad.charge_bearer_needs_review is True
        assert r_our_bad.our_bank_commission_amount is None
        assert r_our_bad.supplier_deducted_fee_amount == 0.0
        assert r_our_bad.swift_reconciliation_notes and "71F" in r_our_bad.swift_reconciliation_notes

        # 3. SHA with :33B: and repetitive :71F: -> deducted from beneficiary, NO double deduction
        raw_sha = (
            ":20:FT/D03/SHA71F\n"
            f":32A:{yymmdd}USD9950,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:SHA\n"
            ":71F:USD30,00\n"
            ":71F:USD20,00\n"
        )
        r_sha = _confirm_and_reconcile(raw_sha, "sha_71f.txt", requested_bearer="SHA")
        assert r_sha.swift_charge_bearer == "SHA"
        assert r_sha.charge_bearer_needs_review is False
        assert r_sha.gross_transferred_amount == 10000.0
        assert r_sha.supplier_deducted_fee_amount == 50.0
        assert r_sha.net_received_amount == 9950.0
        assert r_sha.our_bank_commission_amount is None

        # 4. BEN with :71F: and NO :33B: -> gross reconstructed (:32A: + :71F:), net stays :32A: (NO double deduction)
        raw_ben = (
            ":20:FT/D03/BEN71F\n"
            f":32A:{yymmdd}USD9960,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:BEN\n"
            ":71F:USD40,00\n"
        )
        r_ben = _confirm_and_reconcile(raw_ben, "ben_71f.txt", requested_bearer="BEN")
        assert r_ben.swift_charge_bearer == "BEN"
        assert r_ben.charge_bearer_needs_review is False
        assert r_ben.gross_transferred_amount == 10000.0
        assert r_ben.supplier_deducted_fee_amount == 40.0
        assert r_ben.net_received_amount == 9960.0
        assert r_ben.our_bank_commission_amount is None

        # 5. BEN with contradictory :71G: -> NOT booked as our_bank_commission; flagged for review
        raw_ben_71g = (
            ":20:FT/D03/BEN71G\n"
            f":32A:{yymmdd}USD10025,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:BEN\n"
            ":71G:USD25,00\n"
        )
        r_ben_bad = _confirm_and_reconcile(raw_ben_71g, "ben_71g.txt", requested_bearer="BEN")
        assert r_ben_bad.swift_charge_bearer == "BEN"
        assert r_ben_bad.charge_bearer_needs_review is True
        assert r_ben_bad.our_bank_commission_amount is None
        assert r_ben_bad.swift_reconciliation_notes and "71G" in r_ben_bad.swift_reconciliation_notes

        # 6. OUR cross-currency :71G: (EUR) -> keeps commission in EUR, never subtracts from USD :32A:
        raw_our_fx = (
            ":20:FT/D03/OUR71GFX\n"
            f":32A:{yymmdd}USD10000,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:OUR\n"
            ":71G:EUR12,00\n"
        )
        r_our_fx = _confirm_and_reconcile(raw_our_fx, "our_71g_fx.txt", requested_bearer="OUR")
        assert r_our_fx.swift_charge_bearer == "OUR"
        assert r_our_fx.gross_transferred_amount == 10000.0
        assert r_our_fx.supplier_deducted_fee_amount == 0.0
        assert r_our_fx.net_received_amount == 10000.0
        assert r_our_fx.our_bank_commission_amount == 12.0
        assert r_our_fx.our_bank_commission_currency == "EUR"
        assert r_our_fx.our_bank_commission_egp == 660.0  # 12 * 55

        # 7. SHA with cross-currency :33B: (EUR vs USD :32A:/:71F:) -> do NOT reconstruct gross; flag for review
        raw_sha_33b_fx = (
            ":20:FT/D03/SHA33BFX\n"
            f":32A:{yymmdd}USD9975,00\n"
            ":33B:EUR10000,00\n"
            ":59:/1234567890\n"
            "D03 Supplier Ltd\n"
            ":71A:SHA\n"
            ":71F:USD25,00\n"
        )
        r_sha_fx = _confirm_and_reconcile(raw_sha_33b_fx, "sha_33b_fx.txt", requested_bearer="SHA")
        assert r_sha_fx.swift_charge_bearer == "SHA"
        assert r_sha_fx.charge_bearer_needs_review is True
        assert r_sha_fx.gross_transferred_amount == 9975.0
        assert r_sha_fx.supplier_deducted_fee_amount is None
        assert r_sha_fx.net_received_amount is None
        assert r_sha_fx.our_bank_commission_amount is None
        assert r_sha_fx.swift_reconciliation_notes and "cross-currency :33B:" in r_sha_fx.swift_reconciliation_notes


# ── 3. Downstream Gross (Form 4) vs Net (Supplier Ledger) vs Separate Commission ─

class TestDownstreamGrossVsNet:
    def test_form4_uses_gross_ledger_uses_net_settlement_separates_commission(self, db):
        session, imp = db
        pay = _create_approved_payment(session, imp, amount=10000.0, charge_bearer="OUR")
        reconciled = fa_service.reconcile_swift_service(
            session,
            pay.payment_id,
            SwiftReconciliationRequest(
                swift_reference_no="SWF-SPLIT-01",
                swift_receipt_date=date.today(),
                swift_transferred_amount=10000.0,
                swift_transferred_currency="USD",
                swift_charge_bearer="OUR",
                gross_transferred_amount=10000.0,
                supplier_deducted_fee_amount=50.0,
                our_bank_commission_amount=20.0,
                our_bank_commission_currency="USD",
                variance_reason_code="INTERMEDIARY_FEE",
            ),
            current_user_name="finance_approver",
        )

        # Form 4 / banking comparison uses GROSS (10000) and exposes NET (9950)
        cmp = get_file_invoice_swift_comparison(session, imp.import_file_id)
        assert cmp["total_swift_transferred_amount"] == 10000.0
        assert cmp["total_swift_gross_amount"] == 10000.0
        assert cmp["total_swift_net_received_amount"] == 9950.0
        assert cmp["total_supplier_deducted_fee_amount"] == 50.0
        assert cmp["total_our_bank_commission_egp"] == 1000.0

        f4_match = evaluate_form4_value_match(session, imp.import_file_id, 10000.0, "USD")
        assert f4_match["transfer_amount"] == 10000.0
        assert f4_match["transfer_gross_amount"] == 10000.0
        assert f4_match["transfer_net_amount"] == 9950.0
        assert f4_match["form4_matches_transfer"] is True

        # Supplier ledger prefers NET (9950)
        ccy, ledger_amt = ls.payment_currency_and_amount(reconciled)
        assert (ccy, ledger_amt) == ("USD", 9950.0)

        # Actual settlement emits our_bank_commission_egp as a SEPARATE bank expense row
        agg = aggregate_shipment_invoices_service(session, imp.import_file_id)
        comm_rows = [inv for inv in agg.invoices if inv.invoice_id == f"SWF-COMM-{pay.payment_id}"]
        assert len(comm_rows) == 1
        assert comm_rows[0].party_type == "BANK"
        assert comm_rows[0].category == "Bank & Financing Charges"
        assert comm_rows[0].amount_egp == 1000.0
        assert comm_rows[0].source_module == "SWIFT Bank Commission"

        goods_rows = [inv for inv in agg.invoices if inv.invoice_id.startswith("COMM-")]
        assert len(goods_rows) == 1
        assert goods_rows[0].paid_amount_egp == pytest.approx(9950.0 * 50.0, abs=0.01)

    def test_legacy_null_columns_fallback_cleanly(self, db):
        session, imp = db
        legacy = PaymentRequestSession(
            payment_code="PAY-LEGACY-D03",
            title="Legacy Payment",
            import_file_id=imp.import_file_id,
            supplier_name="D03 Supplier Ltd",
            payment_type="ADVANCE_PAYMENT",
            requested_amount=10000.0,
            currency_code="USD",
            exchange_rate=50.0,
            requested_amount_egp=500000.0,
            due_date=date.today(),
            request_date=date.today(),
            status="Paid",
            swift_reference_no="SWF-LEGACY-01",
            swift_transferred_amount=10000.0,
            swift_transferred_currency="USD",
            paid_amount_egp=500000.0,
            paid_exchange_rate=50.0,
            is_active=True,
        )
        session.add(legacy)
        session.commit()
        session.refresh(legacy)

        assert ls.payment_currency_and_amount(legacy) == ("USD", 10000.0)
        cmp = get_file_invoice_swift_comparison(session, imp.import_file_id)
        assert cmp["total_swift_transferred_amount"] == 10000.0
        assert cmp["total_swift_gross_amount"] == 10000.0
        assert cmp["total_swift_net_received_amount"] == 10000.0
        assert cmp["total_our_bank_commission_egp"] == 0.0

        agg = aggregate_shipment_invoices_service(session, imp.import_file_id)
        assert not [inv for inv in agg.invoices if inv.invoice_id.startswith("SWF-COMM-")]


# ── 4. Alembic migration upgrade / double-upgrade / CHECK / downgrade / re-upgrade ─

def test_alembic_d03_migration_roundtrip(tmp_path):
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.exc import IntegrityError
    from database import migration_runner

    db_file = tmp_path / "test_d03_mig.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")

    prev_rev = "e9f2a5b8c0d4"
    target_rev = "f1a3b6c9d2e5"

    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS payment_request_sessions"))
        conn.execute(
            text(
                """
                CREATE TABLE payment_request_sessions (
                    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payment_code VARCHAR(50) NOT NULL UNIQUE,
                    title VARCHAR(200) NOT NULL,
                    import_file_id INTEGER,
                    po_id INTEGER,
                    supplier_id INTEGER,
                    supplier_name VARCHAR(200) NOT NULL,
                    project_id INTEGER,
                    payment_type VARCHAR(50) NOT NULL,
                    requested_amount FLOAT NOT NULL,
                    advance_percentage FLOAT,
                    currency_code VARCHAR(10) NOT NULL,
                    exchange_rate FLOAT NOT NULL,
                    requested_amount_egp FLOAT NOT NULL,
                    due_date DATE NOT NULL,
                    request_date DATE NOT NULL,
                    status VARCHAR(50) NOT NULL,
                    beneficiary_name VARCHAR(200),
                    bank_name VARCHAR(200),
                    swift_code VARCHAR(50),
                    iban_account_no VARCHAR(100),
                    bank_country VARCHAR(100),
                    swift_reference_no VARCHAR(100),
                    swift_receipt_date DATE,
                    swift_transferred_amount FLOAT,
                    swift_transferred_currency VARCHAR(10),
                    swift_variance_amount FLOAT,
                    swift_variance_status VARCHAR(50),
                    swift_processing_days INTEGER,
                    swift_reconciliation_notes TEXT,
                    paid_amount_egp FLOAT,
                    paid_exchange_rate FLOAT,
                    notes TEXT,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL,
                    created_by VARCHAR(100),
                    updated_by VARCHAR(100)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO payment_request_sessions (
                    payment_code, title, supplier_name, payment_type,
                    requested_amount, currency_code, exchange_rate, requested_amount_egp,
                    due_date, request_date, status, is_active, version, created_at, updated_at
                ) VALUES (
                    'PAY-MIG-1', 'Migration Test', 'Sup', 'ADVANCE_PAYMENT',
                    1000.0, 'USD', 50.0, 50000.0,
                    '2026-12-28', '2026-12-28', 'Draft', 1, 1, '2026-12-28 00:00:00', '2026-12-28 00:00:00'
                )
                """
            )
        )
        conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("DELETE FROM alembic_version"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:rev)"), {"rev": prev_rev})

    cfg = migration_runner.build_alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    expected_cols = {
        "charge_bearer",
        "swift_charge_bearer",
        "charge_bearer_mismatch",
        "charge_bearer_ocr_confidence",
        "charge_bearer_needs_review",
        "gross_transferred_amount",
        "our_bank_commission_amount",
        "our_bank_commission_currency",
        "our_bank_commission_egp",
        "supplier_deducted_fee_amount",
        "net_received_amount",
        "variance_reason_code",
        "variance_reason_notes",
    }

    try:
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, target_rev)
            # Idempotent double-upgrade
            command.upgrade(cfg, target_rev)

            cols = {c["name"] for c in sa_inspect(conn).get_columns("payment_request_sessions")}
            assert expected_cols.issubset(cols)
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == target_rev
            row = conn.execute(
                text("SELECT payment_code, charge_bearer FROM payment_request_sessions WHERE payment_code='PAY-MIG-1'")
            ).fetchone()
            assert row == ("PAY-MIG-1", None)

            # CHECK constraints reject invalid charge_bearer / swift_charge_bearer
            with pytest.raises(IntegrityError):
                conn.execute(
                    text("UPDATE payment_request_sessions SET charge_bearer = 'BAD' WHERE payment_code = 'PAY-MIG-1'")
                )
            with pytest.raises(IntegrityError):
                conn.execute(
                    text("UPDATE payment_request_sessions SET swift_charge_bearer = 'XYZ' WHERE payment_code = 'PAY-MIG-1'")
                )
            conn.execute(
                text("UPDATE payment_request_sessions SET charge_bearer = 'OUR', swift_charge_bearer = 'SHA' WHERE payment_code = 'PAY-MIG-1'")
            )

            # Downgrade preserves existing row
            command.downgrade(cfg, prev_rev)
            cols_after_down = {c["name"] for c in sa_inspect(conn).get_columns("payment_request_sessions")}
            assert "charge_bearer" not in cols_after_down
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == prev_rev
            assert conn.execute(text("SELECT payment_code FROM payment_request_sessions")).scalar_one() == "PAY-MIG-1"

            # Re-upgrade cleanly
            command.upgrade(cfg, target_rev)
            cols_after_reup = {c["name"] for c in sa_inspect(conn).get_columns("payment_request_sessions")}
            assert expected_cols.issubset(cols_after_reup)
            assert conn.execute(text("SELECT payment_code FROM payment_request_sessions")).scalar_one() == "PAY-MIG-1"
    finally:
        engine.dispose()


# ── 5. RBAC check: AUDITOR_VIEWER blocked on write routes (403) ───────────────

def test_auditor_viewer_blocked_on_payment_write_routes(db):
    session, _ = db
    viewer_role = session.query(Role).filter(Role.role_code == "AUDITOR_VIEWER").first()
    assert viewer_role is not None
    viewer = User(
        username="d03_auditor",
        full_name="D03 Auditor",
        email="d03_auditor@test.local",
        hashed_password="not-used-in-jwt-test",
        is_active=True,
        role_id=viewer_role.role_id,
        must_change_password=False,
    )
    session.add(viewer)
    session.commit()
    session.refresh(viewer)

    token = create_access_token({"sub": str(viewer.user_id), "tv": viewer.token_version or 0})

    def override_get_db():
        yield session

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(main.app)
        headers = {"Authorization": f"Bearer {token}"}
        r_create = client.post(
            "/api/v1/financial-approval/payment-requests",
            headers=headers,
            json={
                "title": "Blocked Request",
                "supplier_name": "D03 Supplier",
                "requested_amount": 100.0,
                "currency_code": "USD",
                "exchange_rate": 50.0,
                "due_date": date.today().isoformat(),
                "charge_bearer": "OUR",
            },
        )
        assert r_create.status_code == 403

        r_reconcile = client.post(
            "/api/v1/financial-approval/payment-requests/1/reconcile-swift",
            headers=headers,
            json={
                "swift_reference_no": "SWF-BLOCKED",
                "swift_receipt_date": date.today().isoformat(),
                "swift_transferred_amount": 100.0,
                "swift_transferred_currency": "USD",
                "swift_charge_bearer": "OUR",
            },
        )
        assert r_reconcile.status_code == 403
    finally:
        main.app.dependency_overrides.pop(get_db, None)


# ── 6. Review hardening regressions ───────────────────────────────────────────

def test_mixed_currency_71f_and_thousands_comma_parsing():
    raw = (
        ":20:REFMIXED\n"
        ":32A:261228USD1,250\n"
        ":33B:USD1,000,000\n"
        ":71A:SHA\n"
        ":71F:USD25,00\n"
        ":71F:EUR10,50\n"
    )
    parsed = parse_swift_mt103_text(raw)
    assert parsed["amount"] == 1250.0
    assert parsed["instructed_amount"] == 1000000.0
    assert parsed["sender_charges_currency"] == "USD"
    assert parsed["sender_charges_amount"] == 25.0
    assert parsed["sender_charges_by_currency"] == {"USD": 25.0, "EUR": 10.5}

    match = match_swift_against_payment_request(parsed, type("R", (), {"requested_amount": 1250.0, "currency_code": "USD", "charge_bearer": "SHA"})())
    assert match["fees_summary"]["mixed_currency_charges"] is True
    assert match["fees_summary"]["sender_charges_by_currency"] == {"USD": 25.0, "EUR": 10.5}


def test_strict_net_le_gross_and_gross_vs_requested_variance_reason():
    from fastapi import HTTPException
    from modules.financial_approval.validators import compute_swift_gross_fees_net, require_variance_reason

    with pytest.raises(HTTPException) as exc_net:
        compute_swift_gross_fees_net(100.0, gross_transferred_amount=100.0, net_received_amount=100.01)
    assert exc_net.value.status_code == 422

    with pytest.raises(HTTPException) as exc_var:
        require_variance_reason(
            variance_amount=0.0,
            requested_amount=10000.0,
            gross_transferred_amount=9900.0,
            net_received_amount=9900.0,
        )
    assert exc_var.value.status_code == 422
    assert exc_var.value.detail["code"] == "FA_SWIFT_VARIANCE_REASON_REQUIRED"


def test_supplier_ledger_draft_pairs_net_fx_with_net_egp(db):
    session, imp = db
    pay = _create_approved_payment(session, imp, amount=10000.0, charge_bearer="SHA")
    fa_service.reconcile_swift_service(
        session,
        pay.payment_id,
        SwiftReconciliationRequest(
            swift_reference_no="SWF-LEDGER-NET-01",
            swift_receipt_date=date.today(),
            swift_transferred_amount=10000.0,
            swift_transferred_currency="USD",
            swift_charge_bearer="SHA",
            gross_transferred_amount=10000.0,
            supplier_deducted_fee_amount=50.0,
            variance_reason_code="CORRESPONDENT_FEE",
        ),
        current_user_name="finance_approver",
    )
    drafts = ls._payment_drafts(session, imp.supplier_id, {imp.import_file_id: imp})
    target = [d for d in drafts if d.payment_id == pay.payment_id]
    assert len(target) == 1
    assert target[0].amount_fx == 9950.0
    assert target[0].amount_egp == 9950.0 * 50.0
