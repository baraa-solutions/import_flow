"""Unit & integration tests for CUSTOMS-ADVANCE policy (DECISIONS.md 2026-12-31 §2).

Verifies:
- Concrete numeric example from WHT_CUSTOMS_AUDIT.md Part B:
    50,000 EUR goods + 2,000 EUR origin-country tax - 15,000 EUR advance = 37,000 EUR Net to pay
    @ 50.00 EGP/EUR -> customs_total_fx = 52,000.00 EUR, fob_customs_value_egp = 2,600,000.00 EGP.
- ADVANCE_DEDUCTION is separated from commercial DISCOUNT (never lowers total_discounts_fx or customs_total_fx).
- Origin-country tax is NEVER excluded automatically or by estimate.
- Commercial discounts still reduce customs value (51,000.00 EUR).
- Financing markup is still excluded from customs value.
- Revised invoices adopt the new commercial total (54,000.00 EUR).
- fob_valuation_service honors customs_total_fx, amount_is_net_after_advance, and never subtracts advance_deducted_amount.
- Migration d9f1b3c5e7a9 round-trips cleanly and preserves CHECK and partial unique indexes.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.financial_settlement.fob_valuation_service import (
    FOB_NET_VALUE_INVALID,
    FobInvoiceInput,
    apply_customs_rates,
    resolve_commercial_gross_before_advance,
    resolve_fob_valuation,
    value_fob_invoices,
)
from modules.import_files.model import ImportFile
from modules.supplier_invoices.schemas import (
    SupplierInvoiceChargeCreate,
    SupplierInvoiceChargeUpdate,
    SupplierInvoiceCreate,
    SupplierInvoiceLineCreate,
    SupplierInvoiceReviseRequest,
    SupplierInvoiceUpdate,
)
from modules.supplier_invoices.service import SupplierInvoicesService
from modules.suppliers.model import Supplier


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)()


@pytest.fixture
def si_env():
    engine, db = _make_session()
    uid = uuid.uuid4().hex[:6].upper()
    sup = Supplier(
        supplier_code=f"SUP-{uid}",
        company_name="Advance Policy Supplier",
        supplier_type="MANUFACTURER",
        registration_type="FACTORY",
        foreign_exporter_id=f"EXP-{uid}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    svc = SupplierInvoicesService(db)
    yield db, svc, sup
    db.close()
    engine.dispose()


@pytest.fixture
def fob_db():
    engine, db = _make_session()
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    db.add(eur)
    db.flush()
    db.add(
        ExchangeRate(
            currency_id=eur.currency_id,
            customs_rate=Decimal("50.00"),
            commercial_rate=Decimal("51.00"),
            effective_date=date(2026, 1, 1),
            is_active=True,
        )
    )
    db.commit()
    clear_currency_cache()
    yield db
    db.close()
    clear_currency_cache()
    engine.dispose()


def _create_example_invoice(
    svc: SupplierInvoicesService,
    supplier_id: int,
    *,
    goods_fx: str = "50000.00",
    origin_tax_fx: str = "2000.00",
    advance_charge_fx: str | None = "15000.00",
    header_advance_fx: str | None = None,
    discount_fx: str | None = None,
    financing_fee_fx: str | None = None,
    financing_included: bool = False,
    invoice_number: str | None = None,
):
    charges = []
    if origin_tax_fx is not None:
        charges.append(
            SupplierInvoiceChargeCreate(
                charge_type="OTHER",
                description="Origin country tax",
                amount_fx=Decimal(origin_tax_fx),
                affects_customs_base=True,
            )
        )
    if advance_charge_fx is not None:
        charges.append(
            SupplierInvoiceChargeCreate(
                charge_type="ADVANCE_DEDUCTION",
                description="Less advance payment already transferred",
                amount_fx=Decimal(advance_charge_fx),
                affects_customs_base=True,  # must be forced False
            )
        )
    if discount_fx is not None:
        charges.append(
            SupplierInvoiceChargeCreate(
                charge_type="DISCOUNT",
                description="Commercial discount",
                amount_fx=Decimal(discount_fx),
            )
        )
    if financing_fee_fx is not None:
        charges.append(
            SupplierInvoiceChargeCreate(
                charge_type="FINANCING_FEE",
                description="Supplier deferred financing markup",
                amount_fx=Decimal(financing_fee_fx),
                is_included_in_goods_value=financing_included,
            )
        )

    payload = SupplierInvoiceCreate(
        supplier_id=supplier_id,
        invoice_role="COMMERCIAL",
        invoice_number=invoice_number or f"CI-{uuid.uuid4().hex[:6].upper()}",
        invoice_date=date(2026, 6, 1),
        currency_code="EUR",
        incoterm_code="FOB",
        # Only the baseline fixture actually has a printed 37,000 net. Other
        # cases exercise recomputation from edited charges without a printed amount.
        printed_total_fx=(
            Decimal("37000.00")
            if (advance_charge_fx or header_advance_fx) == "15000.00" and discount_fx is None
            and financing_fee_fx is None and goods_fx == "50000.00" and origin_tax_fx == "2000.00"
            else None
        ),
        advance_deducted_fx=Decimal(header_advance_fx) if header_advance_fx is not None else None,
        lines=[
            SupplierInvoiceLineCreate(
                line_no=1,
                line_kind="GOODS",
                description_en="Industrial Machinery",
                quantity=Decimal("1"),
                uom_code="SET",
                unit_price_fx=Decimal(goods_fx),
                line_total_fx=Decimal(goods_fx),
            )
        ],
        charges=charges,
    )
    return svc.create_invoice(payload, actor="tester")


# ── SupplierInvoice tests ─────────────────────────────────────────────────────


class TestSupplierInvoiceAdvancePolicy:
    def test_advance_charge_does_not_reduce_customs_total_or_discounts(self, si_env):
        _db, svc, sup = si_env
        res = _create_example_invoice(svc, sup.supplier_id)

        assert res["subtotal_goods_fx"] == Decimal("50000.00")
        assert res["total_charges_fx"] == Decimal("2000.00")
        assert res["total_discounts_fx"] == Decimal("0.00")
        assert res["advance_deducted_fx"] == Decimal("15000.000000")
        assert res["computed_total_fx"] == Decimal("52000.00")
        assert res["customs_total_fx"] == Decimal("52000.00")
        assert res["net_due_after_advance_fx"] == Decimal("37000.00")

        adv_charges = [c for c in res["charges"] if c.charge_type == "ADVANCE_DEDUCTION"]
        assert len(adv_charges) == 1
        assert adv_charges[0].affects_customs_base is False

    def test_header_advance_deducted_fx_preserved_without_charge(self, si_env):
        _db, svc, sup = si_env
        res = _create_example_invoice(
            svc, sup.supplier_id, advance_charge_fx=None, header_advance_fx="15000.00"
        )

        assert res["advance_deducted_fx"] == Decimal("15000.000000")
        assert res["total_discounts_fx"] == Decimal("0.00")
        assert res["customs_total_fx"] == Decimal("52000.00")
        assert res["net_due_after_advance_fx"] == Decimal("37000.00")

    def test_header_and_charge_advance_not_double_counted(self, si_env):
        _db, svc, sup = si_env
        res = _create_example_invoice(
            svc, sup.supplier_id, advance_charge_fx="15000.00", header_advance_fx="15000.00"
        )

        assert res["advance_deducted_fx"] == Decimal("15000.000000")
        assert res["customs_total_fx"] == Decimal("52000.00")
        assert res["net_due_after_advance_fx"] == Decimal("37000.00")

    def test_commercial_discount_still_reduces_customs_value(self, si_env):
        _db, svc, sup = si_env
        res = _create_example_invoice(svc, sup.supplier_id, discount_fx="1000.00")

        assert res["total_discounts_fx"] == Decimal("1000.00")
        assert res["advance_deducted_fx"] == Decimal("15000.000000")
        assert res["computed_total_fx"] == Decimal("51000.00")
        assert res["customs_total_fx"] == Decimal("51000.00")
        assert res["net_due_after_advance_fx"] == Decimal("36000.00")

    def test_financing_markup_excluded_from_customs_total_both_modes(self, si_env):
        _db, svc, sup = si_env
        # Separate financing fee (not included in goods value)
        r1 = _create_example_invoice(
            svc, sup.supplier_id, financing_fee_fx="500.00", financing_included=False
        )
        assert r1["financing_markup_fx"] == Decimal("500.00")
        assert r1["computed_total_fx"] == Decimal("52500.00")
        assert r1["customs_total_fx"] == Decimal("52000.00")
        assert r1["advance_deducted_fx"] == Decimal("15000.000000")

        # Financing fee marked as already included in goods line (50,500 goods incl. 500 markup + 2,000 origin tax)
        r2 = _create_example_invoice(
            svc, sup.supplier_id, goods_fx="50500.00", financing_fee_fx="500.00", financing_included=True
        )
        assert r2["financing_markup_fx"] == Decimal("500.00")
        assert r2["computed_total_fx"] == Decimal("52500.00")
        assert r2["customs_total_fx"] == Decimal("52000.00")

    def test_origin_tax_is_not_excluded_even_if_affects_customs_base_false(self, si_env):
        _db, svc, sup = si_env
        payload = SupplierInvoiceCreate(
            supplier_id=sup.supplier_id,
            invoice_role="COMMERCIAL",
            invoice_number="CI-TAX-CHECK",
            invoice_date=date(2026, 6, 1),
            currency_code="EUR",
            incoterm_code="FOB",
            lines=[
                SupplierInvoiceLineCreate(
                    line_no=1,
                    line_kind="GOODS",
                    description_en="Goods",
                    quantity=Decimal("1"),
                    uom_code="SET",
                    unit_price_fx=Decimal("50000.00"),
                    line_total_fx=Decimal("50000.00"),
                )
            ],
            charges=[
                SupplierInvoiceChargeCreate(
                    charge_type="OTHER",
                    description="Origin country tax",
                    amount_fx=Decimal("2000.00"),
                    affects_customs_base=False,
                )
            ],
        )
        res = svc.create_invoice(payload, actor="tester")
        assert res["customs_total_fx"] == Decimal("52000.00")

    def test_revised_invoice_adopts_new_total_and_updates_advance(self, si_env):
        _db, svc, sup = si_env
        r1 = _create_example_invoice(svc, sup.supplier_id)
        assert r1["customs_total_fx"] == Decimal("52000.00")

        r2 = svc.revise_invoice(
            r1["invoice_id"],
            SupplierInvoiceReviseRequest(
                lines=[
                    SupplierInvoiceLineCreate(
                        line_no=1,
                        line_kind="GOODS",
                        description_en="Revised Goods",
                        quantity=Decimal("1"),
                        uom_code="SET",
                        unit_price_fx=Decimal("52000.00"),
                        line_total_fx=Decimal("52000.00"),
                    )
                ],
                charges=[
                    SupplierInvoiceChargeCreate(
                        charge_type="OTHER",
                        description="Origin country tax",
                        amount_fx=Decimal("2000.00"),
                    )
                ],
            ),
            actor="tester",
        )
        assert r2["revision_no"] == 2
        assert r2["customs_total_fx"] == Decimal("54000.00")
        assert r2["computed_total_fx"] == Decimal("54000.00")
        assert r2["advance_deducted_fx"] == Decimal("0.000000")
        assert r2["net_due_after_advance_fx"] == Decimal("54000.00")

    def test_add_update_delete_advance_charge_and_header_update(self, si_env):
        _db, svc, sup = si_env
        res = _create_example_invoice(svc, sup.supplier_id, advance_charge_fx=None)
        inv_id = res["invoice_id"]
        assert res["advance_deducted_fx"] == Decimal("0.000000")

        ch = svc.add_charge(
            inv_id,
            SupplierInvoiceChargeCreate(
                charge_type="ADVANCE_DEDUCTION",
                amount_fx=Decimal("10000.00"),
                affects_customs_base=True,
            ),
            actor="tester",
        )
        assert ch.affects_customs_base is False
        after_add = svc.get_invoice_response(inv_id)
        assert after_add["advance_deducted_fx"] == Decimal("10000.000000")
        assert after_add["customs_total_fx"] == Decimal("52000.00")
        assert after_add["net_due_after_advance_fx"] == Decimal("42000.00")

        svc.update_charge(
            ch.charge_id,
            SupplierInvoiceChargeUpdate(amount_fx=Decimal("15000.00")),
            actor="tester",
        )
        after_upd = svc.get_invoice_response(inv_id)
        assert after_upd["advance_deducted_fx"] == Decimal("15000.000000")
        assert after_upd["customs_total_fx"] == Decimal("52000.00")
        assert after_upd["net_due_after_advance_fx"] == Decimal("37000.00")

        svc.delete_charge(ch.charge_id, actor="tester")
        after_del = svc.get_invoice_response(inv_id)
        assert after_del["advance_deducted_fx"] == Decimal("0.000000")
        assert after_del["customs_total_fx"] == Decimal("52000.00")
        assert after_del["net_due_after_advance_fx"] == Decimal("52000.00")

        after_hdr = svc.update_invoice(
            inv_id,
            SupplierInvoiceUpdate(advance_deducted_fx=Decimal("15000.12")),
            actor="tester",
        )
        assert after_hdr["advance_deducted_fx"] == Decimal("15000.12")
        assert after_hdr["customs_total_fx"] == Decimal("52000.00")


# ── fob_valuation_service tests ───────────────────────────────────────────────


class TestFobValuationAdvancePolicy:
    def _import_file(self, db, invoices_data, code="IMP-ADV-01") -> ImportFile:
        imp = ImportFile(
            import_file_code=code,
            company_name="Sorour Logistics",
            supplier_name="Hamburg GmbH",
            invoices_data=invoices_data,
            form46_date=date(2026, 6, 1),
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)
        return imp

    def test_amount_52000_with_advance_15000_keeps_customs_value_2600000(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-1",
                    "amount": 52000.0,
                    "advance_deducted_amount": 15000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 52000.0
        assert val.lines[0].advance_deducted_amount == 15000.0
        assert val.customs_value_egp == 2600000.0  # NOT 1,850,000.0!

    def test_amount_37000_net_after_advance_adds_advance_back(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-2",
                    "amount": 37000.0,
                    "amount_is_net_after_advance": True,
                    "advance_deducted_amount": 15000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-02",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].gross_amount == 52000.0
        assert val.lines[0].net_fob_foreign == 52000.0
        assert val.customs_value_egp == 2600000.0

    def test_explicit_customs_total_fx_52000_wins(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-3",
                    "amount": 37000.0,
                    "customs_total_fx": 52000.0,
                    "advance_deducted_amount": 15000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-03",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 52000.0
        assert val.customs_value_egp == 2600000.0

    def test_commercial_discount_reduces_customs_value_not_advance(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-4",
                    "amount": 52000.0,
                    "discount_amount": 1000.0,
                    "advance_deducted_amount": 15000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-04",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 51000.0
        assert val.customs_value_egp == 2550000.0

    def test_financing_markup_excluded_even_with_customs_total_or_advance(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-5",
                    "amount": 37500.0,
                    "amount_is_net_after_advance": True,
                    "advance_deducted_amount": 15000.0,
                    "financing_markup_amount": 500.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-05",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 52000.0
        assert val.customs_value_egp == 2600000.0

    def test_revised_invoice_amount_54000(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-6",
                    "amount": 54000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-06",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 54000.0
        assert val.customs_value_egp == 2700000.0

    def test_string_false_flag_does_not_add_advance(self, fob_db):
        imp = self._import_file(
            fob_db,
            [
                {
                    "invoice_no": "CI-ADV-7",
                    "amount": 52000.0,
                    "amount_is_net_after_advance": "false",
                    "advance_deducted_amount": 15000.0,
                    "currency": "EUR",
                    "invoice_date": "2026-06-01",
                }
            ],
            code="IMP-ADV-07",
        )
        val = resolve_fob_valuation(fob_db, imp.import_file_id)
        assert val.lines[0].net_fob_foreign == 52000.0
        assert val.customs_value_egp == 2600000.0

    def test_negative_advance_or_customs_total_raises_422(self):
        with pytest.raises(HTTPException) as exc1:
            resolve_commercial_gross_before_advance(52000.0, -10.0, invoice_no="CI-NEG-1")
        assert exc1.value.status_code == 422
        assert exc1.value.detail["code"] == FOB_NET_VALUE_INVALID

        with pytest.raises(HTTPException) as exc2:
            resolve_commercial_gross_before_advance(52000.0, 0.0, customs_total_fx=-1.0, invoice_no="CI-NEG-2")
        assert exc2.value.status_code == 422
        assert exc2.value.detail["code"] == FOB_NET_VALUE_INVALID

    def test_pure_value_fob_invoices_never_subtracts_advance(self):
        lines, _ = value_fob_invoices(
            [
                FobInvoiceInput(
                    invoice_no="PURE-1",
                    currency="EUR",
                    gross_amount=52000.0,
                    fallback_rate=50.0,
                    advance_deducted_amount=15000.0,
                )
            ]
        )
        apply_customs_rates(lines, {"EUR": 50.0})
        assert lines[0].net_fob_foreign == 52000.0
        assert lines[0].customs_value_egp == 2600000.0


# ── Migration & DB constraint test ───────────────────────────────────────────


def test_migration_d9f1b3c5e7a9_roundtrip_and_constraints(tmp_path: Path):
    from database import migration_runner

    db_file = tmp_path / "mig_customs_advance.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        # Build exact pre-d9f1b3c5e7a9 schema for supplier_invoices & supplier_invoice_charges
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('e4a6c8d0f2b4')"))
            conn.execute(
                text(
                    "CREATE TABLE suppliers ("
                    "supplier_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
                    "supplier_code VARCHAR(50) NOT NULL UNIQUE)"
                )
            )
            conn.execute(text("INSERT INTO suppliers (supplier_code) VALUES ('S-MIG')"))
            conn.execute(
                text(
                    "CREATE TABLE supplier_invoices ("
                    "invoice_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
                    "supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id), "
                    "invoice_role VARCHAR(20) NOT NULL, "
                    "invoice_number VARCHAR(100) NOT NULL, "
                    "normalized_invoice_number VARCHAR(100) NOT NULL, "
                    "currency_code VARCHAR(3) NOT NULL, "
                    "is_active BOOLEAN NOT NULL DEFAULT 1, "
                    "approval_status VARCHAR(20) NOT NULL DEFAULT 'DRAFT', "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX uq_supplier_invoice_active_number "
                    "ON supplier_invoices (supplier_id, invoice_role, normalized_invoice_number) "
                    "WHERE is_active = 1 AND approval_status NOT IN ('SUPERSEDED','CANCELLED')"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE supplier_invoice_charges ("
                    "charge_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, "
                    "invoice_id INTEGER NOT NULL REFERENCES supplier_invoices(invoice_id) ON DELETE CASCADE, "
                    "charge_type VARCHAR(30) NOT NULL, "
                    "amount_fx NUMERIC(14, 2) NOT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "updated_at DATETIME NOT NULL, "
                    "CONSTRAINT ck_sic_charge_type CHECK ("
                    "charge_type IN ('FREIGHT','INSURANCE','PACKING','HANDLING','SURCHARGE','FINANCING_FEE','DISCOUNT','OTHER')"
                    "))"
                )
            )

        cfg = migration_runner.build_alembic_config()
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

        # Upgrade e4a6c8d0f2b4 -> d9f1b3c5e7a9
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "d9f1b3c5e7a9")
            conn.commit()

        insp = inspect(engine)
        cols = {c["name"]: c for c in insp.get_columns("supplier_invoices")}
        assert "advance_deducted_fx" in cols
        assert "NUMERIC" in str(cols["advance_deducted_fx"]["type"]).upper()
        si_indexes = {idx["name"] for idx in insp.get_indexes("supplier_invoices")}
        assert "uq_supplier_invoice_active_number" in si_indexes

        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            sup_id = conn.execute(text("SELECT supplier_id FROM suppliers WHERE supplier_code = 'S-MIG'")).scalar()
            conn.execute(
                text(
                    "INSERT INTO supplier_invoices (supplier_id, invoice_role, invoice_number, normalized_invoice_number, "
                    "currency_code, advance_deducted_fx, created_at, updated_at) "
                    "VALUES (:sid, 'COMMERCIAL', 'CI-MIG-1', 'CI-MIG-1', 'EUR', 15000.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"sid": sup_id},
            )
            inv_id = conn.execute(
                text("SELECT invoice_id FROM supplier_invoices WHERE invoice_number = 'CI-MIG-1'")
            ).scalar()
            conn.execute(
                text(
                    "INSERT INTO supplier_invoice_charges (invoice_id, charge_type, amount_fx, created_at, updated_at) "
                    "VALUES (:iid, 'ADVANCE_DEDUCTION', 15000.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"iid": inv_id},
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO supplier_invoice_charges (invoice_id, charge_type, amount_fx, created_at, updated_at) "
                        "VALUES (:iid, 'INVALID_TYPE', 100.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {"iid": inv_id},
                )

        # Downgrade must refuse while ADVANCE_DEDUCTION rows exist
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            cfg.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="ADVANCE_DEDUCTION"):
                command.downgrade(cfg, "e4a6c8d0f2b4")
            conn.rollback()

        # Delete ADVANCE_DEDUCTION row and verify clean downgrade -> upgrade
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM supplier_invoice_charges WHERE charge_type = 'ADVANCE_DEDUCTION'"))

        with engine.connect() as conn:
            cfg.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="advance_deducted_fx"):
                command.downgrade(cfg, "e4a6c8d0f2b4")
            conn.rollback()
        with engine.begin() as conn:
            assert conn.scalar(text("SELECT advance_deducted_fx FROM supplier_invoices")) == 15000
            conn.execute(text("UPDATE supplier_invoices SET advance_deducted_fx = 0"))

        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "e4a6c8d0f2b4")
            conn.commit()

        insp2 = inspect(engine)
        assert "advance_deducted_fx" not in {c["name"] for c in insp2.get_columns("supplier_invoices")}
        assert "uq_supplier_invoice_active_number" in {idx["name"] for idx in insp2.get_indexes("supplier_invoices")}

        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "d9f1b3c5e7a9")
            conn.commit()

        insp3 = inspect(engine)
        assert "advance_deducted_fx" in {c["name"] for c in insp3.get_columns("supplier_invoices")}
        assert "uq_supplier_invoice_active_number" in {idx["name"] for idx in insp3.get_indexes("supplier_invoices")}
        with engine.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
    finally:
        engine.dispose()

def test_printed_net_to_pay_on_header_and_corrected_invoice(si_env):
    _, svc, sup = si_env
    item = svc.create_invoice(
        SupplierInvoiceCreate(
            supplier_id=sup.supplier_id, invoice_role="COMMERCIAL", invoice_number="HEADER",
            currency_code="EUR", printed_total_fx=Decimal("37000"),
            advance_deducted_fx=Decimal("15000"),
        ),
        actor="tester",
    )
    assert item["customs_total_fx"] == Decimal("52000")
    assert item["net_due_after_advance_fx"] == Decimal("37000")
    revised = svc.update_invoice(
        item["invoice_id"], SupplierInvoiceUpdate(printed_total_fx=Decimal("39000")), actor="tester"
    )
    assert revised["customs_total_fx"] == Decimal("54000")
    assert revised["net_due_after_advance_fx"] == Decimal("39000")


def test_net_total_correction_advances_and_discount_do_not_apply_twice(fob_db):
    inv = {
        "invoice_no": "CORRECTED", "invoice_date": "2026-06-01", "currency": "EUR",
        "amount": "39000.000001", "advance_deducted_amount": "15000.123456",
        "amount_is_net_after_advance": True, "customs_total_fx": "52000",
        "origin_tax_amount": "2000", "discount_amount": "300",
    }
    imp = TestFobValuationAdvancePolicy()._import_file(fob_db, [inv])
    val = resolve_fob_valuation(fob_db, imp.import_file_id)
    assert Decimal(str(val.lines[0].net_fob_foreign)) == Decimal("54000.123457")
    assert Decimal(str(val.customs_value_egp)) == Decimal("2700006.172850")
    assert Decimal(str(val.lines[0].advance_deducted_amount)) == Decimal("15000.123456")


def test_fully_prepaid_zero_is_never_replaced_by_legacy_total(fob_db):
    inv = {
        "invoice_no": "PAID", "invoice_date": "2026-06-01", "currency": "EUR",
        "amount": 0, "total_amount": 52000, "advance_deducted_amount": 52000,
        "amount_is_net_after_advance": True,
    }
    imp = TestFobValuationAdvancePolicy()._import_file(fob_db, [inv])
    assert resolve_fob_valuation(fob_db, imp.import_file_id).customs_value_egp == 2600000


@pytest.mark.parametrize("engine", ["tariff", "landed"])
def test_customs_engines_reinstate_only_deducted_advance(fob_db, engine):
    from modules.common.system_parameters import seed_default_parameters
    from modules.customs_tariff.schemas import CustomsTariffCreate
    from modules.customs_tariff.service import create_tariff_service, simulate_import_file_customs_duty_service
    from modules.financial_settlement.landed_cost_simulation_service import simulate_estimated_landed_cost_service

    seed_default_parameters(fob_db)
    inv = {
        "invoice_no": "ADVANCE-CIF", "invoice_date": "2026-06-01", "currency": "EUR",
        "amount": "37000", "advance_deducted_amount": "15000",
        "amount_is_net_after_advance": True, "origin_tax_amount": "2000",
    }
    imp = TestFobValuationAdvancePolicy()._import_file(fob_db, [inv])
    imp.hs_code = "8536410000"
    imp.incoterm_code = "CIF"
    fob_db.commit()
    create_tariff_service(fob_db, CustomsTariffCreate(
        hs_code=imp.hs_code, hs_description="Test tariff", customs_duty_rate=Decimal("5"),
        vat_rate=Decimal("14"), schedule_tax_rate=Decimal("0"), development_fee_rate=Decimal("0"),
        import_fee_rate=Decimal("0"), customs_service_fee_rate=Decimal("1"),
    ))
    if engine == "tariff":
        result = simulate_import_file_customs_duty_service(fob_db, imp.import_file_id)
        assert result.breakdown.fob_value_egp == Decimal("2600000")
    else:
        result = simulate_estimated_landed_cost_service(fob_db, imp.import_file_id)
        assert result.total_fob_fc == 52000
        assert result.total_fob_egp == 2600000


# ── Round 2 review regression tests (#1–#9) ──────────────────────────────────


def test_r2_f1_explicit_customs_total_does_not_subtract_financing_twice():
    from modules.financial_settlement.commercial_value import invoice_value

    amounts = invoice_value({
        "invoice_no": "CI-R2-1",
        "amount": "37000",
        "customs_total_fx": "52000",
        "financing_markup_amount": "500",
        "amount_is_net_after_advance": False,
    })
    assert amounts.goods == Decimal("52000")
    assert amounts.financing == Decimal("0")


def test_r2_f2_supplier_invoice_numeric_14_2_and_response_parity(si_env):
    from pydantic import ValidationError
    from modules.supplier_invoices.schemas import SupplierInvoiceResponse

    _db, svc, sup = si_env
    created = svc.create_invoice(
        SupplierInvoiceCreate(
            supplier_id=sup.supplier_id,
            invoice_role="COMMERCIAL",
            invoice_number="CI-R2-SCALE",
            currency_code="EUR",
            printed_total_fx=Decimal("37000.00"),
            advance_deducted_fx=Decimal("15000.12"),
        ),
        actor="tester",
    )
    assert created["advance_deducted_fx"] == Decimal("15000.12")
    assert created["computed_total_fx"] == Decimal("52000.12")
    assert created["customs_total_fx"] == Decimal("52000.12")
    assert created["net_due_after_advance_fx"] == Decimal("37000.00")

    orm_row = svc.get_invoice(created["invoice_id"])
    validated = SupplierInvoiceResponse.model_validate(orm_row)
    assert validated.advance_deducted_fx == created["advance_deducted_fx"]
    assert validated.computed_total_fx == created["computed_total_fx"]
    assert validated.customs_total_fx == created["customs_total_fx"]
    assert validated.net_due_after_advance_fx == created["net_due_after_advance_fx"]

    with pytest.raises(ValidationError):
        SupplierInvoiceUpdate(advance_deducted_fx=Decimal("15000.123456"))


def test_r2_f3_import_file_response_emits_customs_goods_value_fx(fob_db):
    from modules.import_files.schemas import ImportFileResponse

    raw_invoices = [
        {
            "invoice_no": "CI-R2-3A",
            "amount": "37000",
            "advance_deducted_amount": "15000",
            "amount_is_net_after_advance": True,
            "currency": "EUR",
        },
        {
            "invoice_no": "CI-R2-3B",
            "amount": 0,
            "advance_deducted_amount": 52000,
            "amount_is_net_after_advance": True,
            "currency": "EUR",
        },
    ]
    imp = TestFobValuationAdvancePolicy()._import_file(fob_db, raw_invoices, code="IMP-R2-F3")
    dumped = ImportFileResponse.model_validate(imp).model_dump(mode="json")
    assert Decimal(dumped["invoices_data"][0]["customs_goods_value_fx"]) == Decimal("52000")
    assert Decimal(dumped["invoices_data"][1]["customs_goods_value_fx"]) == Decimal("52000")
    # Persisted DB JSON must remain unmodified.
    fob_db.refresh(imp)
    assert "customs_goods_value_fx" not in imp.invoices_data[0]
    assert "customs_goods_value_fx" not in imp.invoices_data[1]


def test_r2_f4_explicit_null_advance_amount_falls_back_to_advance_deducted_fx():
    from modules.financial_settlement.commercial_value import invoice_value

    amounts = invoice_value({
        "invoice_no": "CI-R2-4",
        "amount": "37000",
        "amount_is_net_after_advance": True,
        "advance_deducted_amount": None,
        "advance_deducted_fx": "15000",
    })
    assert amounts.advance == Decimal("15000")
    assert amounts.goods == Decimal("52000")


def test_r2_f5_revise_header_only_with_charges_preserves_printed_and_advance(si_env):
    _db, svc, sup = si_env
    r1 = svc.create_invoice(
        SupplierInvoiceCreate(
            supplier_id=sup.supplier_id,
            invoice_role="COMMERCIAL",
            invoice_number="CI-R2-HDR",
            currency_code="EUR",
            printed_total_fx=Decimal("37000.00"),
            advance_deducted_fx=Decimal("15000.00"),
        ),
        actor="tester",
    )
    assert r1["customs_total_fx"] == Decimal("52000.00")

    r2 = svc.revise_invoice(
        r1["invoice_id"],
        SupplierInvoiceReviseRequest(
            charges=[
                SupplierInvoiceChargeCreate(
                    charge_type="OTHER",
                    description="Origin country tax",
                    amount_fx=Decimal("2000.00"),
                )
            ]
        ),
        actor="tester",
    )
    assert r2["printed_total_fx"] == Decimal("37000.00")
    assert r2["advance_deducted_fx"] == Decimal("15000.00")
    assert r2["customs_total_fx"] == Decimal("52000.00")
    assert r2["net_due_after_advance_fx"] == Decimal("37000.00")


def test_r2_f6_fob_valuation_large_decimal_precision():
    lines, _ = value_fob_invoices(
        [
            FobInvoiceInput(
                invoice_no="LARGE-1",
                currency="EUR",
                gross_amount=Decimal("100000000.123456"),
                fallback_rate=50.0,
            )
        ]
    )
    apply_customs_rates(lines, {"EUR": Decimal("50.123456")})
    expected = (Decimal("100000000.123456") * Decimal("50.123456")).quantize(
        Decimal("0.000001")
    )
    assert lines[0].customs_value_egp == expected
    assert isinstance(lines[0].customs_value_egp, Decimal)
    assert lines[0].net_fob_foreign == Decimal("100000000.123456")


def test_r2_f7_header_advance_update_rejected_when_advance_charge_exists(si_env):
    _db, svc, sup = si_env
    res = _create_example_invoice(svc, sup.supplier_id)
    with pytest.raises(HTTPException) as exc:
        svc.update_invoice(
            res["invoice_id"],
            SupplierInvoiceUpdate(advance_deducted_fx=Decimal("9999.00")),
            actor="tester",
        )
    assert exc.value.status_code == 409

    # create_invoice with conflicting header advance + ADVANCE_DEDUCTION charge -> 409
    with pytest.raises(HTTPException) as exc_create:
        _create_example_invoice(
            svc, sup.supplier_id, advance_charge_fx="15000.00", header_advance_fx="9999.00"
        )
    assert exc_create.value.status_code == 409

    # revise_invoice with conflicting header advance + ADVANCE_DEDUCTION charge -> 409
    with pytest.raises(HTTPException) as exc_revise:
        svc.revise_invoice(
            res["invoice_id"],
            SupplierInvoiceReviseRequest(advance_deducted_fx=Decimal("9999.00")),
            actor="tester",
        )
    assert exc_revise.value.status_code == 409


def test_r2_f8_tariff_service_uses_invoice_no_fallback_label(fob_db):
    from modules.common.system_parameters import seed_default_parameters
    from modules.customs_tariff.schemas import CustomsTariffCreate
    from modules.customs_tariff.service import create_tariff_service, simulate_import_file_customs_duty_service

    seed_default_parameters(fob_db)
    create_tariff_service(fob_db, CustomsTariffCreate(
        hs_code="8536410000", hs_description="Test tariff", customs_duty_rate=Decimal("5"),
        vat_rate=Decimal("14"), schedule_tax_rate=Decimal("0"), development_fee_rate=Decimal("0"),
        import_fee_rate=Decimal("0"), customs_service_fee_rate=Decimal("1"),
    ))
    # One valid invoice + one missing-currency invoice using invoice_no (no invoice_number key)
    imp = TestFobValuationAdvancePolicy()._import_file(
        fob_db,
        [
            {"invoice_no": "CI-VALID-1", "currency": "EUR", "amount": "1000"},
            {"invoice_no": "CI-LABEL-88", "currency": "", "amount": "500"},
        ],
        code="IMP-R2-F8",
    )
    imp.hs_code = "8536410000"
    imp.incoterm_code = "CIF"
    fob_db.commit()
    result = simulate_import_file_customs_duty_service(fob_db, imp.import_file_id)
    assert any(s.get("po_number") == "CI-LABEL-88" for s in result.skipped_lines)


def test_r2_f9_migration_non_sqlite_idempotency(monkeypatch):
    import importlib.util
    from types import SimpleNamespace

    mig_path = (
        Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "d9f1b3c5e7a9_supplier_invoice_advance_deducted.py"
    )
    spec = importlib.util.spec_from_file_location("mig_r2_f9", mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    dropped, created = [], []
    monkeypatch.setattr(mod.op, "drop_constraint", lambda *a, **k: dropped.append((a, k)))
    monkeypatch.setattr(mod.op, "create_check_constraint", lambda *a, **k: created.append((a, k)))

    class FakeInspector:
        def __init__(self, sqltext):
            self._sqltext = sqltext

        def get_check_constraints(self, table):
            return [{"name": "ck_sic_charge_type", "sqltext": self._sqltext}]

    conn = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    # Already migrated -> idempotent no-op
    monkeypatch.setattr(mod.sa, "inspect", lambda _c: FakeInspector(mod._NEW_CHECK_EXPR))
    mod._replace_charge_check(conn, allow_advance=True)
    assert dropped == [] and created == []

    # Old constraint present -> drops and creates once
    monkeypatch.setattr(mod.sa, "inspect", lambda _c: FakeInspector(mod._OLD_CHECK_EXPR))
    mod._replace_charge_check(conn, allow_advance=True)
    assert len(dropped) == 1 and len(created) == 1
