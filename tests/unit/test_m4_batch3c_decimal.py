"""M4-BATCH3C verification tests:
- All 23 formerly-deferred financial columns across 9 tables are exact Numeric(20,6)/(20,8)
- Excluded non-money Float columns remain Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service math in customs_clearance_quotations, customs_consultation, and import_documentation
  uses pure Decimal (no Decimal/float TypeError, JSON-safe serialization)
- Alembic b7d9f1a3c5e7 roundtrip: e4a6c8d0f2b4 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, row counts, exact Decimal sums, indexes, triggers, sqlite_sequence,
  inline CHECK constraints, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Float, Numeric, create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.currencies.model import Currency
from modules.customs_clearance_quotations.model import (
    ClearanceServicePriceListItem,
    CustomsClearanceQuotationItem,
    CustomsClearanceRFQ,
)
from modules.customs_clearance_quotations.service import quote_total, recalculate_rfq_metrics
from modules.customs_consultation.model import (
    BrokerPriceList,
    BrokerPriceListItem,
    CustomsBrokerQuoteItem,
    CustomsConsultationSession,
)
from modules.customs_consultation.repository import CustomsConsultationRepository
from modules.customs_consultation.schemas import (
    CustomsBrokerQuoteItemCreate,
    CustomsConsultationCreate,
)
from modules.customs_consultation.service import _recompute_metrics
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_documentation.model import (
    BankingDocumentSession,
    CustomsDeclarationDraft,
    POPackingReconciliationSession,
)
from modules.import_documentation.repository import create_customs_declaration
from modules.import_documentation.schemas import CustomsDeclarationCreate
from modules.import_files.model import ImportFile

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "e4a6c8d0f2b4"
NEW_REV = "b7d9f1a3c5e7"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "clearance_price_list_items": [
        ("unit_price", 20, 6),
    ],
    "customs_clearance_quotations": [
        ("clearance_fee", 20, 6),
        ("inland_transport_fee", 20, 6),
        ("inspection_fee", 20, 6),
        ("port_expenses", 20, 6),
        ("miscellaneous_fee", 20, 6),
        ("total_cost", 20, 6),
    ],
    "customs_clearance_rfqs": [
        ("lowest_clearance_cost", 20, 6),
    ],
    "broker_price_list_items": [
        ("standard_price", 20, 6),
        ("min_price", 20, 6),
        ("max_price", 20, 6),
    ],
    "customs_broker_quote_items": [
        ("unit_price", 20, 6),
        ("total_amount", 20, 6),
    ],
    "customs_consultation_sessions": [
        ("estimated_duties_egp", 20, 6),
        ("total_broker_fees_egp", 20, 6),
    ],
    "banking_document_sessions": [
        ("amount", 20, 6),
    ],
    "customs_declaration_drafts": [
        ("total_cif_val_egp", 20, 6),
        ("total_customs_duties_egp", 20, 6),
        ("total_vat_egp", 20, 6),
    ],
    "po_packing_reconciliation_sessions": [
        ("total_invoice_amount", 20, 6),
        ("swift_total_at_approval", 20, 6),
        ("swift_difference_amount", 20, 6),
        ("swift_difference_pct", 20, 8),
    ],
}

EXCLUDED_NON_MONEY_FLOAT_COLUMNS: dict[str, list[str]] = {
    "customs_clearance_rfqs": ["gross_weight_kg", "cbm"],
    "customs_broker_quote_items": ["qty"],
    "customs_consultation_sessions": ["readiness_percentage"],
    "po_packing_reconciliation_sessions": [
        "total_packages",
        "total_net_weight_kg",
        "total_gross_weight_kg",
        "total_cbm",
    ],
}


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def test_all_23_model_columns_are_exact_numeric():
    total_cols = 0
    for table_name, expected_cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in expected_cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
                f"{table_name}.{col_name} must be Numeric({prec},{scale}), got {col.type!r}"
            )
            assert col.type.precision == prec, f"{table_name}.{col_name} precision mismatch"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale mismatch"
            total_cols += 1
    assert total_cols == 23


def test_excluded_non_money_columns_remain_float():
    for table_name, col_names in EXCLUDED_NON_MONEY_FLOAT_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name in col_names:
            col = table.c[col_name]
            assert isinstance(col.type, Float), (
                f"{table_name}.{col_name} must remain Float, got {col.type!r}"
            )


def _seed_refs(session):
    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-B3C-001",
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=Decimal("10000.00"),
        estimated_cost_currency="USD",
        is_active=True,
    )
    broker = ExternalServiceProvider(
        provider_id=1,
        partner_code="BRK-B3C-001",
        partner_name="Test Broker",
        partner_type="Customs Broker",
        is_active=True,
    )
    curr = Currency(
        currency_id=1,
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="E£",
        is_active=True,
    )
    session.add_all([imp, broker, curr])
    session.flush()
    return imp, broker


def test_orm_decimal_roundtrip_all_9_tables(db_session):
    imp, broker = _seed_refs(db_session)
    today = date(2026, 12, 31)

    cpli = ClearanceServicePriceListItem(
        provider_id=broker.provider_id,
        provider_name=broker.partner_name,
        port_name="Alexandria",
        unit_price=Decimal("1234.567891"),
        currency="EGP",
    )
    rfq = CustomsClearanceRFQ(
        rfq_code="CRFQ-000001",
        title="Test Clearance RFQ",
        port_name="Alexandria",
        import_file_id=imp.import_file_id,
        gross_weight_kg=1250.5,
        cbm=12.75,
        lowest_clearance_cost=Decimal("9876.543219"),
    )
    db_session.add(rfq)
    db_session.flush()
    quot = CustomsClearanceQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=broker.provider_id,
        provider_name=broker.partner_name,
        clearance_fee=Decimal("2500.111111"),
        inland_transport_fee=Decimal("4000.222222"),
        inspection_fee=Decimal("1000.333333"),
        port_expenses=Decimal("2000.444444"),
        miscellaneous_fee=Decimal("375.432109"),
        total_cost=Decimal("9876.543219"),
        currency="EGP",
    )
    bpl = BrokerPriceList(
        price_list_code="PL-2026-001",
        title="Broker Tariff",
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        effective_from=today,
    )
    db_session.add(bpl)
    db_session.flush()
    bpli = BrokerPriceListItem(
        price_list_id=bpl.price_list_id,
        expense_name="Clearance Fee",
        category="CLEARANCE_FEES",
        unit_type="PER_INVOICE",
        standard_price=Decimal("3500.123456"),
        min_price=Decimal("3000.111111"),
        max_price=Decimal("4000.999999"),
        currency="EGP",
    )
    cs = CustomsConsultationSession(
        consultation_code="CUS-2026-001",
        title="Test Consultation",
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        import_file_id=imp.import_file_id,
        readiness_percentage=66.7,
        estimated_duties_egp=Decimal("150000.123456"),
        total_broker_fees_egp=Decimal("12500.654321"),
    )
    db_session.add(cs)
    db_session.flush()
    cbqi = CustomsBrokerQuoteItem(
        consultation_id=cs.consultation_id,
        expense_name="Handling",
        category="PORT_HANDLING",
        unit_price=Decimal("6250.327161"),
        qty=2.0,
        total_amount=Decimal("12500.654322"),
        currency="EGP",
    )
    bdoc = BankingDocumentSession(
        bank_doc_code="FORM4-2026-001",
        doc_type="Form 4",
        import_file_id=imp.import_file_id,
        bank_name="NBE",
        amount=Decimal("99999.123456"),
        currency_code="USD",
    )
    decl = CustomsDeclarationDraft(
        declaration_code="DEC46-2026-001",
        import_file_id=imp.import_file_id,
        acid_number="1234567890123456789",
        total_cif_val_egp=Decimal("500000.123456"),
        total_customs_duties_egp=Decimal("50000.234567"),
        total_vat_egp=Decimal("77000.345678"),
    )
    recon = POPackingReconciliationSession(
        session_code="REC-2026-0001",
        import_file_id=imp.import_file_id,
        total_invoice_amount=Decimal("45678.123456"),
        total_packages=10.0,
        total_net_weight_kg=100.5,
        total_gross_weight_kg=120.75,
        total_cbm=4.25,
        swift_total_at_approval=Decimal("45600.000000"),
        swift_difference_amount=Decimal("-78.123456"),
        swift_difference_pct=Decimal("0.17103038"),
    )
    db_session.add_all([cpli, quot, bpli, cbqi, bdoc, decl, recon])
    db_session.commit()
    db_session.expire_all()

    got_cpli = db_session.get(ClearanceServicePriceListItem, cpli.price_item_id)
    assert isinstance(got_cpli.unit_price, Decimal)
    assert got_cpli.unit_price == Decimal("1234.567891")

    got_rfq = db_session.get(CustomsClearanceRFQ, rfq.rfq_id)
    assert isinstance(got_rfq.lowest_clearance_cost, Decimal)
    assert got_rfq.lowest_clearance_cost == Decimal("9876.543219")
    assert isinstance(got_rfq.gross_weight_kg, float)
    assert isinstance(got_rfq.cbm, float)

    got_quot = db_session.get(CustomsClearanceQuotationItem, quot.quotation_id)
    assert isinstance(got_quot.total_cost, Decimal)
    assert got_quot.total_cost == Decimal("9876.543219")

    got_bpli = db_session.get(BrokerPriceListItem, bpli.item_id)
    assert isinstance(got_bpli.standard_price, Decimal)
    assert got_bpli.min_price == Decimal("3000.111111")
    assert got_bpli.max_price == Decimal("4000.999999")

    got_cs = db_session.get(CustomsConsultationSession, cs.consultation_id)
    assert isinstance(got_cs.estimated_duties_egp, Decimal)
    assert got_cs.total_broker_fees_egp == Decimal("12500.654321")
    assert isinstance(got_cs.readiness_percentage, float)

    got_cbqi = db_session.get(CustomsBrokerQuoteItem, cbqi.quote_item_id)
    assert isinstance(got_cbqi.unit_price, Decimal)
    assert got_cbqi.total_amount == Decimal("12500.654322")
    assert isinstance(got_cbqi.qty, float)

    got_bdoc = db_session.get(BankingDocumentSession, bdoc.bank_doc_id)
    assert isinstance(got_bdoc.amount, Decimal)
    assert got_bdoc.amount == Decimal("99999.123456")

    got_decl = db_session.get(CustomsDeclarationDraft, decl.declaration_id)
    assert isinstance(got_decl.total_cif_val_egp, Decimal)
    assert got_decl.total_customs_duties_egp == Decimal("50000.234567")
    assert got_decl.total_vat_egp == Decimal("77000.345678")

    got_recon = db_session.get(POPackingReconciliationSession, recon.session_id)
    assert isinstance(got_recon.total_invoice_amount, Decimal)
    assert got_recon.swift_difference_pct == Decimal("0.17103038")
    assert isinstance(got_recon.total_packages, float)
    assert isinstance(got_recon.total_cbm, float)


def test_services_decimal_math_no_typeerror(db_session):
    imp, broker = _seed_refs(db_session)

    # 1. customs_clearance_quotations: quote_total & recalculate_rfq_metrics
    tot = quote_total({
        "clearance_fee": "0.1",
        "inland_transport_fee": "0.2",
        "inspection_fee": Decimal("0.3"),
        "port_expenses": 0,
        "miscellaneous_fee": None,
    })
    assert isinstance(tot, Decimal)
    assert tot == Decimal("0.600000")

    rfq = CustomsClearanceRFQ(
        rfq_code="CRFQ-SVC-1",
        title="Service Test RFQ",
        port_name="Alexandria",
        import_file_id=imp.import_file_id,
    )
    db_session.add(rfq)
    db_session.flush()
    db_session.add(CustomsClearanceQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=broker.provider_id,
        provider_name=broker.partner_name,
        clearance_fee=Decimal("100.10"),
        inland_transport_fee=Decimal("200.20"),
        total_cost=Decimal("300.30"),
        currency="EGP",
    ))
    db_session.flush()
    recalculate_rfq_metrics(db_session, rfq)
    assert isinstance(rfq.lowest_clearance_cost, Decimal)
    assert rfq.lowest_clearance_cost == Decimal("300.30")

    # 2. customs_consultation: repo.create + _recompute_metrics with float fx.rate()
    class _FakeFx:
        def rate(self, currency, on_date):
            return 50.25 if currency == "USD" else 1.0

    cs_in = CustomsConsultationCreate(
        title="FX Decimal Test",
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        import_file_id=imp.import_file_id,
        broker_quote_items=[
            CustomsBrokerQuoteItemCreate(
                expense_name="Broker USD Fee",
                category="CLEARANCE_FEES",
                unit_price=10.105,
                currency="USD",
                qty=2.0,
            ),
            CustomsBrokerQuoteItemCreate(
                expense_name="Local EGP Fee",
                category="CLEARANCE_FEES",
                unit_price=100.005,
                currency="EGP",
                qty=1.0,
            ),
        ],
    )
    cs = CustomsConsultationRepository.create(db_session, cs_in, code="CUS-SVC-1")
    _recompute_metrics(cs, fx=_FakeFx())
    # 10.105 * 2 * 50.25 = 1015.5525; + 100.005 = 1115.5575 -> HALF_UP = 1115.56
    assert isinstance(cs.total_broker_fees_egp, Decimal)
    assert cs.total_broker_fees_egp == Decimal("1115.56")

    # 3. import_documentation: create_customs_declaration preserves Decimal
    decl = create_customs_declaration(
        db_session,
        CustomsDeclarationCreate(
            import_file_id=imp.import_file_id,
            acid_number="1234567890123456789",
            total_cif_val_egp=12345.67,
            total_customs_duties_egp=1234.56,
            total_vat_egp=1901.23,
        ),
        commit=True,
    )
    assert isinstance(decl.total_cif_val_egp, Decimal)
    assert decl.total_cif_val_egp == Decimal("12345.670000")
    assert decl.total_customs_duties_egp == Decimal("1234.560000")
    assert decl.total_vat_egp == Decimal("1901.230000")
    assert json.loads(json.dumps({"v": str(decl.total_vat_egp)}))["v"] == "1901.230000"


def _seed_9_tables_as_float(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    today = date(2026, 12, 31)

    _seed_refs(s)
    s.add(ClearanceServicePriceListItem(
        price_item_id=1, provider_id=1, provider_name="Test Broker", port_name="Alexandria",
        unit_price=Decimal("1500.25"), currency="EGP",
    ))
    s.add(CustomsClearanceRFQ(
        rfq_id=1, rfq_code="CRFQ-MIG-1", title="Mig RFQ", port_name="Alexandria",
        import_file_id=1, gross_weight_kg=500.5, cbm=8.25, lowest_clearance_cost=Decimal("5250.75"),
    ))
    s.flush()
    s.add(CustomsClearanceQuotationItem(
        quotation_id=1, rfq_id=1, provider_id=1, provider_name="Test Broker",
        clearance_fee=Decimal("1000.10"), inland_transport_fee=Decimal("2000.20"),
        inspection_fee=Decimal("500.15"), port_expenses=Decimal("1500.20"),
        miscellaneous_fee=Decimal("250.10"), total_cost=Decimal("5250.75"), currency="EGP",
    ))
    s.add(BrokerPriceList(
        price_list_id=1, price_list_code="PL-MIG-1", title="Mig PL", broker_id=1,
        broker_name="Test Broker", effective_from=today,
    ))
    s.flush()
    s.add(BrokerPriceListItem(
        item_id=1, price_list_id=1, expense_name="Clearance", category="CLEARANCE_FEES",
        unit_type="PER_INVOICE", standard_price=Decimal("2500.50"),
        min_price=Decimal("2000.25"), max_price=Decimal("3000.75"), currency="EGP",
    ))
    s.add(CustomsConsultationSession(
        consultation_id=1, consultation_code="CUS-MIG-1", title="Mig CS", broker_id=1,
        broker_name="Test Broker", import_file_id=1, readiness_percentage=50.0,
        estimated_duties_egp=Decimal("88000.50"), total_broker_fees_egp=Decimal("4500.25"),
    ))
    s.flush()
    s.add(CustomsBrokerQuoteItem(
        quote_item_id=1, consultation_id=1, expense_name="Clearance",
        category="CLEARANCE_FEES", unit_price=Decimal("2250.125"), qty=2.0,
        total_amount=Decimal("4500.25"), currency="EGP",
    ))
    s.add(BankingDocumentSession(
        bank_doc_id=1, bank_doc_code="FORM4-MIG-1", doc_type="Form 4",
        import_file_id=1, bank_name="NBE", amount=Decimal("75000.50"), currency_code="USD",
    ))
    s.add(CustomsDeclarationDraft(
        declaration_id=1, declaration_code="DEC46-MIG-1", import_file_id=1,
        acid_number="1234567890123456789", total_cif_val_egp=Decimal("300000.25"),
        total_customs_duties_egp=Decimal("30000.50"), total_vat_egp=Decimal("46200.75"),
    ))
    s.add(POPackingReconciliationSession(
        session_id=1, session_code="REC-MIG-1", import_file_id=1,
        total_invoice_amount=Decimal("75000.50"), total_packages=5.0,
        total_net_weight_kg=50.0, total_gross_weight_kg=60.0, total_cbm=2.5,
        swift_total_at_approval=Decimal("75100.25"), swift_difference_amount=Decimal("99.75"),
        swift_difference_pct=Decimal("0.13299911"),
    ))
    s.commit()
    s.close()
    engine.dispose()

    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    for table_name in EXPECTED_TARGET_COLUMNS:
        orig_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
        ).fetchone()[0]
        rows = con.execute(f'SELECT * FROM "{table_name}"').fetchall()
        col_names = [r[1] for r in con.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        objs = con.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
            (table_name,),
        ).fetchall()
        float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
        if table_name == "customs_clearance_quotations":
            float_sql = float_sql.replace(
                "quotation_id INTEGER NOT NULL,",
                "quotation_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,",
            ).replace(
                "CONSTRAINT pk_customs_clearance_quotations PRIMARY KEY (quotation_id),",
                "",
            )
            last_paren = float_sql.rfind(")")
            float_sql = (
                float_sql[:last_paren]
                + ", CONSTRAINT ck_ccq_test_nonneg CHECK (total_cost >= 0))"
            )
        con.execute(f'DROP TABLE "{table_name}"')
        con.execute(float_sql)
        if rows:
            placeholders = ",".join("?" for _ in col_names)
            quoted = ",".join(f'"{c}"' for c in col_names)
            con.executemany(f'INSERT INTO "{table_name}" ({quoted}) VALUES ({placeholders})', rows)
        for (idx_sql,) in objs:
            con.execute(idx_sql)

    con.execute("UPDATE sqlite_sequence SET seq = 77 WHERE name = 'customs_clearance_quotations'")
    con.execute(
        "CREATE TRIGGER trg_ccq_test_preserve AFTER INSERT ON customs_clearance_quotations "
        "BEGIN SELECT 1; END"
    )
    con.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    con.execute("DELETE FROM alembic_version")
    con.execute("INSERT INTO alembic_version (version_num) VALUES (?)", (OLD_REV,))
    con.commit()
    con.close()


def _snapshot_metrics(db_path: Path):
    con = sqlite3.connect(db_path)
    try:
        counts = {
            t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in EXPECTED_TARGET_COLUMNS
        }
        sums = {}
        for t, cols in EXPECTED_TARGET_COLUMNS.items():
            expr = ", ".join(f'SUM("{c}")' for c, _p, _s in cols)
            row = con.execute(f'SELECT {expr} FROM "{t}"').fetchone()
            sums[t] = {
                c: (None if v is None else Decimal(str(v)))
                for (c, _p, _s), v in zip(cols, row)
            }
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = {
            t: sorted(
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
                    (t,),
                ).fetchall()
            )
            for t in EXPECTED_TARGET_COLUMNS
        }
        seq_row = (
            con.execute("SELECT seq FROM sqlite_sequence WHERE name='customs_clearance_quotations'").fetchone()
            if con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
            ).fetchone()
            else None
        )
        seq = seq_row[0] if seq_row else None
        ccq_ddl = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='customs_clearance_quotations'"
        ).fetchone()[0]
        return counts, sums, triggers, indexes, seq, ccq_ddl
    finally:
        con.close()


def test_alembic_roundtrip_upgrade_idempotent_downgrade_upgrade(tmp_path):
    db_path = tmp_path / "m4_batch3c_roundtrip.db"
    _seed_9_tables_as_float(db_path)
    counts_0, sums_0, triggers_0, indexes_0, seq_0, ddl_0 = _snapshot_metrics(db_path)
    assert all(c == 1 for c in counts_0.values())
    assert "trg_ccq_test_preserve" in triggers_0
    assert "ck_ccq_test_nonneg" in ddl_0
    assert seq_0 == 77

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade with PRAGMA foreign_keys=ON enforced on the migration connection
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap[col_name]
                assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale, (
                    f"{table_name}.{col_name} expected NUMERIC({prec}, {scale}), got {t!r}"
                )
        for table_name, col_names in EXCLUDED_NON_MONEY_FLOAT_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name in col_names:
                assert isinstance(cmap[col_name], Float), f"{table_name}.{col_name} must remain Float"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        counts_1, sums_1, triggers_1, indexes_1, seq_1, ddl_1 = _snapshot_metrics(db_path)
        assert counts_1 == counts_0
        assert sums_1 == sums_0
        assert triggers_1 == triggers_0
        assert indexes_1 == indexes_0
        assert seq_1 == 77
        assert "ck_ccq_test_nonneg" in ddl_1

        # 2. Idempotent re-run of upgrade()
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b3c_mig", mig_files[0])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
            conn.commit()
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        eng.dispose()

        # 3. Downgrade back to OLD_REV (FLOAT)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, _p, _s in cols:
                assert isinstance(cmap[col_name], Float), f"Expected Float after downgrade on {table_name}.{col_name}"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()

        # 4. Re-upgrade to NEW_REV
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        counts_2, sums_2, triggers_2, indexes_2, seq_2, ddl_2 = _snapshot_metrics(db_path)
        assert counts_2 == counts_0
        assert sums_2 == sums_0
        assert triggers_2 == triggers_0
        assert indexes_2 == indexes_0
        assert seq_2 == 77
        assert "ck_ccq_test_nonneg" in ddl_2
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
