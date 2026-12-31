import pytest
import io
import csv
import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.import_files.model import ImportFile
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import (
    FinancialSettlementCreate,
    ExpenseInvoiceSchema,
    ItemLandedCostSchema,
    OdooExportConfig,
)
from modules.financial_settlement.service import create_settlement_service
from modules.financial_settlement.odoo_export_service import (
    generate_odoo_journal_entry_service,
    export_odoo_csv_service,
    export_odoo_excel_service,
)

# Test in-memory SQLite DB
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()

def _create_sample_settlement(db):
    # 1. Create an Import File
    imp_file = ImportFile(
        import_file_code="IMP-2026-0042",
        company_name="المصرية لمستلزمات الصناعة (EGY Industry)",
        supplier_name="Global Steel & Plastic Co. Ltd",
        project_names="Expansion Project Alexandria 2026",
        current_module="Phase 9",
        current_stage="Settlement",
        progress_percent=90.0,
    )
    db.add(imp_file)
    db.commit()
    db.refresh(imp_file)

    # 2. Create Landed Cost Settlement with all 6 required cost categories:
    # - Freight (Sea)
    # - Clearance (Brokerage)
    # - Local Transport
    # - Customs Duties & Taxes Claim
    # - Demurrage & Storage
    # - Price Adjustment Penalty
    payload = FinancialSettlementCreate(
        import_file_id=imp_file.import_file_id,
        expense_invoices=[
            ExpenseInvoiceSchema(
                invoice_no="INV-SEA-9812",
                category="Freight",
                provider_name="MSC Mediterranean Shipping Co.",
                currency="USD",
                amount_fx=1200.0,
                exchange_rate=50.0, # 60,000 EGP
                amount_egp=60000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="CLR-2026-77",
                category="Brokerage",
                provider_name="Al-Ahram Customs Brokerage",
                currency="EGP",
                amount_fx=15000.0,
                exchange_rate=1.0,
                amount_egp=15000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="TRK-4401",
                category="Local Transport",
                provider_name="Nile Inland Trucking",
                currency="EGP",
                amount_fx=12000.0,
                exchange_rate=1.0,
                amount_egp=12000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="CUSTOMS-DEC-46-991",
                category="Customs Duty",
                provider_name="مصلحة الجمارك المصرية - نافذة",
                currency="EGP",
                amount_fx=85000.0,
                exchange_rate=1.0,
                amount_egp=85000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="DEM-MSC-3310",
                category="Demurrage & Storage",
                provider_name="Alexandria Port Authority / MSC",
                currency="USD",
                amount_fx=300.0,
                exchange_rate=50.0, # 15,000 EGP
                amount_egp=15000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="PEN-VAL-009",
                category="Price Adjustment / Penalty",
                provider_name="Customs Valuation Authority",
                currency="EGP",
                amount_fx=8000.0,
                exchange_rate=1.0,
                amount_egp=8000.0,
                allocation_rule="Value-Based",
            ),
        ],
        item_landed_costs=[
            ItemLandedCostSchema(
                item_code="RAW-PLAST-01",
                item_name="Industrial Plastic Resins",
                qty=1000,
                gross_weight_kg=20000.0,
                cbm=35.0,
                fob_unit_egp=300.0,
                fob_total_egp=300000.0, # 300,000 EGP
            ),
            ItemLandedCostSchema(
                item_code="RAW-STEEL-02",
                item_name="Cold Rolled Steel Coils",
                qty=500,
                gross_weight_kg=15000.0,
                cbm=12.0,
                fob_unit_egp=400.0,
                fob_total_egp=200000.0, # 200,000 EGP
            ),
        ],
        accountant_name="Mahmoud Accounting",
        notes="Full Landed Cost with all expense components",
    )

    record = create_settlement_service(db, payload)
    return imp_file, record

def test_odoo_journal_entry_balanced_math(db_session):
    """
    Test that generated Odoo journal entry is perfectly balanced (Total Debit == Total Credit).
    """
    imp_file, settlement = _create_sample_settlement(db_session)
    entry = generate_odoo_journal_entry_service(db_session, settlement.settlement_id)

    # Total FOB = 300,000 + 200,000 = 500,000
    # Total Expenses = 60,000 + 15,000 + 12,000 + 85,000 + 15,000 + 8,000 = 195,000
    # Total Landed Cost = 695,000 EGP
    assert entry.total_debit == 695000.0
    assert entry.total_credit == 695000.0
    assert entry.is_balanced is True
    assert entry.difference == 0.0
    assert entry.import_file_code == "IMP-2026-0042"
    assert entry.project_name == "Expansion Project Alexandria 2026"

def test_odoo_journal_lines_category_mapping(db_session):
    """
    Test that each required cost category creates a corresponding credit line with appropriate partner.
    """
    imp_file, settlement = _create_sample_settlement(db_session)
    entry = generate_odoo_journal_entry_service(db_session, settlement.settlement_id)

    # Line 0: Debit Landed Cost
    assert entry.lines[0].debit == 695000.0
    assert entry.lines[0].credit == 0.0
    assert entry.lines[0].cost_category == "Goods"

    # Line 1: Supplier FOB
    assert entry.lines[1].partner_name == "Global Steel & Plastic Co. Ltd"
    assert entry.lines[1].credit == 500000.0

    # Expense Lines categories
    categories = [l.cost_category for l in entry.lines]
    assert "Freight" in categories
    assert "Clearance" in categories
    assert "Transport" in categories
    assert "Customs" in categories
    assert "Demurrage" in categories
    assert "Price_Adjustment" in categories

def test_odoo_csv_export_format(db_session):
    """
    BE09-T11: CSV export requires settlement Approved.
    - Calculated settlement -> 409 SETTLEMENT_NOT_APPROVED
    - Approved settlement -> 200 and standard Odoo CSV format
    """
    from fastapi import HTTPException
    from modules.financial_settlement.validators import SETTLEMENT_NOT_APPROVED

    imp_file, settlement = _create_sample_settlement(db_session)
    assert settlement.status == "Calculated"

    # 1. Non-approved settlement raises 409 SETTLEMENT_NOT_APPROVED
    with pytest.raises(HTTPException) as exc:
        export_odoo_csv_service(db_session, settlement.settlement_id)
    assert exc.value.status_code == 409
    assert exc.value.detail.get("code") == SETTLEMENT_NOT_APPROVED
    assert exc.value.detail.get("status") == "Calculated"

    # 2. Approved settlement succeeds
    settlement.status = "Approved"
    db_session.commit()

    csv_str = export_odoo_csv_service(db_session, settlement.settlement_id)

    reader = csv.reader(io.StringIO(csv_str))
    rows = list(reader)
    assert len(rows) > 1

    headers = rows[0]
    assert "line_ids/account_id/code" in headers
    assert "line_ids/debit" in headers
    assert "line_ids/credit" in headers
    assert "line_ids/partner_id/name" in headers

    # Verify first data line has move_id reference
    assert rows[1][0] == f"importflow_settlement_{settlement.settlement_id}"

def test_odoo_excel_export_structure(db_session):
    """
    BE09-T11: Excel export requires settlement Approved.
    - Calculated settlement -> 409 SETTLEMENT_NOT_APPROVED
    - Approved settlement -> generates 3 valid sheets with proper accounting voucher structure.
    """
    from fastapi import HTTPException
    from modules.financial_settlement.validators import SETTLEMENT_NOT_APPROVED

    imp_file, settlement = _create_sample_settlement(db_session)
    assert settlement.status == "Calculated"

    # 1. Non-approved settlement raises 409 SETTLEMENT_NOT_APPROVED
    with pytest.raises(HTTPException) as exc:
        export_odoo_excel_service(db_session, settlement.settlement_id)
    assert exc.value.status_code == 409
    assert exc.value.detail.get("code") == SETTLEMENT_NOT_APPROVED

    # 2. Approved settlement succeeds
    settlement.status = "Approved"
    db_session.commit()

    excel_bytes = export_odoo_excel_service(db_session, settlement.settlement_id)

    wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
    sheet_names = wb.sheetnames
    assert "Odoo_GL_Import" in sheet_names
    assert "Accounting_Voucher" in sheet_names
    assert "Items_Landed_Cost" in sheet_names

    ws_voucher = wb["Accounting_Voucher"]
    assert "Import Landed Cost Journal Voucher" in ws_voucher.cell(row=1, column=1).value

def test_odoo_endpoints_rest_api(client, db_session):
    """
    Test FastAPI REST endpoints for Odoo JSON preview, CSV download, and Excel download (BE09-T11).
    - JSON preview is allowed on Calculated status (status=200).
    - CSV and Excel downloads on Calculated status return 409 SETTLEMENT_NOT_APPROVED.
    - CSV and Excel downloads on Approved status return 200 with appropriate files.
    """
    imp_file, settlement = _create_sample_settlement(db_session)
    assert settlement.status == "Calculated"

    # 1. GET JSON preview works on Calculated settlement
    res_json = client.get(f"/api/v1/financial-settlement/{settlement.settlement_id}/odoo-journal-entry")
    assert res_json.status_code == 200
    data = res_json.json()
    assert data["is_balanced"] is True
    assert data["total_debit"] == 695000.0
    assert len(data["lines"]) == 8 # 1 debit + 1 fob credit + 6 expense credit lines

    # 2. GET CSV on Calculated settlement returns 409
    res_csv_blocked = client.get(f"/api/v1/financial-settlement/{settlement.settlement_id}/export-odoo-csv")
    assert res_csv_blocked.status_code == 409
    assert res_csv_blocked.json().get("detail", {}).get("code") == "SETTLEMENT_NOT_APPROVED"

    # 3. GET Excel on Calculated settlement returns 409
    res_excel_blocked = client.get(f"/api/v1/financial-settlement/{settlement.settlement_id}/export-odoo-excel")
    assert res_excel_blocked.status_code == 409
    assert res_excel_blocked.json().get("detail", {}).get("code") == "SETTLEMENT_NOT_APPROVED"

    # Approve settlement
    settlement.status = "Approved"
    db_session.commit()

    # 4. GET CSV on Approved settlement returns 200
    res_csv = client.get(f"/api/v1/financial-settlement/{settlement.settlement_id}/export-odoo-csv")
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers["content-type"]
    assert "odoo_landed_cost_settlement_" in res_csv.headers["content-disposition"]

    # 5. GET Excel on Approved settlement returns 200
    res_excel = client.get(f"/api/v1/financial-settlement/{settlement.settlement_id}/export-odoo-excel")
    assert res_excel.status_code == 200
    assert "spreadsheetml.sheet" in res_excel.headers["content-type"]
    assert "accounting_landed_cost_voucher_" in res_excel.headers["content-disposition"]


def test_acc2_t02_odoo_clearance_categories_accounts(db_session):
    """
    ACC2-T02: Settlement rows 'Clearance / Customs Broker Fees' 8,000 and
    'Clearance / Port Dues & Wharfage' 3,000 -> two lines on 210300 (broker),
    none on 210500 (customs authority) or 210200 (freight); journal balanced.
    """
    imp_file = ImportFile(
        import_file_code="IMP-2026-T02",
        company_name="Egyptian Import Co",
        supplier_name="Global Supplier",
    )
    db_session.add(imp_file)
    db_session.commit()
    db_session.refresh(imp_file)

    payload = FinancialSettlementCreate(
        import_file_id=imp_file.import_file_id,
        expense_invoices=[
            ExpenseInvoiceSchema(
                invoice_no="CLR-01",
                category="Clearance / Customs Broker Fees",
                provider_name="Broker Ahmed",
                currency="EGP",
                amount_fx=8000.0,
                exchange_rate=1.0,
                amount_egp=8000.0,
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="CLR-02",
                category="Clearance / Port Dues & Wharfage",
                provider_name="Alexandria Port Dues",
                currency="EGP",
                amount_fx=3000.0,
                exchange_rate=1.0,
                amount_egp=3000.0,
                allocation_rule="Value-Based",
            ),
        ],
        item_landed_costs=[
            ItemLandedCostSchema(
                item_code="ITM-01",
                item_name="Item 1",
                qty=100,
                fob_unit_egp=100.0,
                fob_total_egp=10000.0,
            ),
        ],
        accountant_name="Accountant",
    )
    settlement = create_settlement_service(db_session, payload)
    entry = generate_odoo_journal_entry_service(db_session, settlement.settlement_id)

    assert entry.is_balanced is True
    # Accounts:
    # Debit 110400 = 10,000 + 11,000 = 21,000
    # Credit 210100 (Supplier) = 10,000
    # Credit 210300 (Customs Broker) = 8,000 + 3,000 = 11,000 (two lines on 210300)
    # None on 210500 (Customs Authority) or 210200 (Freight)
    broker_lines = [l for l in entry.lines if l.account_code == "210300"]
    assert len(broker_lines) == 2
    assert {l.credit for l in broker_lines} == {8000.0, 3000.0}
    assert all(l.cost_category == "Clearance" for l in broker_lines)

    customs_lines = [l for l in entry.lines if l.account_code == "210500"]
    assert len(customs_lines) == 0

    freight_lines = [l for l in entry.lines if l.account_code == "210200"]
    assert len(freight_lines) == 0


def test_acc2_t13_tax_aware_journal_flag(db_session):
    """
    ACC2-T13: Tax-aware Odoo Journal Entry with import_vat_recoverable=True.
    Validates:
    - 500k FOB + 100k Duty + 150k Customs VAT + 11.4k Broker (10k base + 1.4k VAT - 300 WHT) = 761.4k
    - Dr Inventory = 610,000 (net of recoverable VAT: 761,400 - 151,400)
    - Dr VAT Input = 151,400 (150k customs VAT + 1.4k broker VAT)
    - Cr Supplier = 500,000
    - Cr Customs Authority = 250,000 (100k duty + 150k VAT)
    - Cr Broker Net Payable = 11,100
    - Cr WHT Payable = 300
    - Total debits (761,400) == Total credits (761,400), balanced down to 0.00 difference.
    """
    imp_file = ImportFile(
        import_file_code="IMP-TAX-2026-01",
        company_name="المصرية للصناعات المتطورة",
        supplier_name="Bavaria Machinery GmbH",
        project_names="Factory Line 2",
    )
    db_session.add(imp_file)
    db_session.commit()
    db_session.refresh(imp_file)

    payload = FinancialSettlementCreate(
        import_file_id=imp_file.import_file_id,
        expense_invoices=[
            ExpenseInvoiceSchema(
                invoice_no="DECL46-9901/import_duty_amount",
                category="Customs Duty",
                provider_name="Egyptian Customs Authority",
                currency="EGP",
                amount_fx=100000.0,
                exchange_rate=1.0,
                amount_egp=100000.0,
                duty_component="import_duty_amount",
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="DECL46-9901/vat_amount",
                category="VAT",
                provider_name="Egyptian Customs Authority",
                currency="EGP",
                amount_fx=150000.0,
                exchange_rate=1.0,
                amount_egp=150000.0,
                duty_component="vat_amount",
                allocation_rule="Value-Based",
            ),
            ExpenseInvoiceSchema(
                invoice_no="INV-BRK-880",
                category="Brokerage",
                provider_name="El-Nour Customs Broker",
                currency="EGP",
                amount_fx=11400.0,
                exchange_rate=1.0,
                amount_egp=11400.0,
                vat_amount_egp=1400.0,
                wht_amount_egp=300.0,
                net_payable_egp=11100.0,
                allocation_rule="Value-Based",
            ),
        ],
        item_landed_costs=[
            ItemLandedCostSchema(
                item_code="MACH-001",
                item_name="Industrial CNC Machine",
                qty=1,
                fob_unit_egp=500000.0,
                fob_total_egp=500000.0,
            ),
        ],
        accountant_name="Senior Accountant",
    )
    from modules.external_service_providers.model import ExternalServiceProvider
    db_session.add(
        ExternalServiceProvider(
            partner_code="BRK-ACC2-T13",
            partner_name="El-Nour Customs Broker",
            partner_type="Customs Broker",
            country="Egypt",
            wht_subject=True,
        )
    )
    db_session.flush()
    settlement = create_settlement_service(db_session, payload)

    config = OdooExportConfig(
        import_vat_recoverable=True,
        inventory_account_code="110400",
        vat_input_account_code="110500",
        supplier_account_code="210100",
        customs_authority_account_code="210500",
        customs_broker_account_code="210300",
        wht_payable_account_code="210900",
    )
    entry = generate_odoo_journal_entry_service(db_session, settlement.settlement_id, config=config)

    assert entry.is_balanced is True
    assert entry.difference == 0.0
    assert entry.total_debit == 761400.0
    assert entry.total_credit == 761400.0

    # Debits:
    inv_line = next(l for l in entry.lines if l.account_code == "110400")
    assert inv_line.debit == 610000.0

    vat_input_line = next(l for l in entry.lines if l.account_code == "110500")
    assert vat_input_line.debit == 151400.0

    # Credits:
    sup_line = next(l for l in entry.lines if l.account_code == "210100")
    assert sup_line.credit == 500000.0

    customs_lines = [l for l in entry.lines if l.account_code == "210500"]
    assert sum(l.credit for l in customs_lines) == 250000.0

    broker_line = next(l for l in entry.lines if l.account_code == "210300")
    assert broker_line.credit == 11100.0

    wht_line = next(l for l in entry.lines if l.account_code == "210900")
    assert wht_line.credit == 300.0


def _make_user_with_perms(db, role_code: str, username: str, perm_codes: list[str], *, is_admin: bool = False):
    from modules.auth.security import create_access_token, hash_password
    from modules.users.model import Permission, Role, RolePermission, User

    role = Role(role_code=role_code, name_en=role_code, name_ar=role_code, is_active=True)
    db.add(role)
    db.flush()

    for code in perm_codes:
        perm = db.query(Permission).filter(Permission.permission_code == code).first()
        if perm is None:
            module_name, action = code.split(".", 1)
            perm = Permission(
                permission_code=code,
                module_name=module_name,
                action=action,
                name_en=code,
                name_ar=code,
            )
            db.add(perm)
            db.flush()
        db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))

    user = User(
        username=username,
        email=f"{username}@test.local",
        full_name=username,
        hashed_password=hash_password("TestPass123!"),
        role="ADMIN" if is_admin else role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(
        {"sub": str(user.user_id), "username": user.username, "role": user.role, "tv": user.token_version or 0}
    )
    return user, {"Authorization": f"Bearer {token}"}


def test_odoo_export_requires_both_view_and_reports_export(client, db_session, monkeypatch):
    """
    F32:31: /export-odoo-csv and /export-odoo-excel require BOTH financial_settlement.view AND reports.export.
    - Unauthenticated -> 401
    - financial_settlement.view ONLY -> 403 on CSV/Excel, 200 on JSON preview
    - reports.export ONLY -> 403 on CSV/Excel and JSON preview
    - BOTH financial_settlement.view + reports.export -> 409 on Calculated, 200 on Approved
    - ADMIN -> 200 on Approved
    """
    import modules.auth.permissions as auth_permissions
    from modules.auth.permissions import invalidate_permission_cache

    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    invalidate_permission_cache()

    try:
        _imp_file, settlement = _create_sample_settlement(db_session)
        sid = settlement.settlement_id
        csv_url = f"/api/v1/financial-settlement/{sid}/export-odoo-csv"
        excel_url = f"/api/v1/financial-settlement/{sid}/export-odoo-excel"
        preview_url = f"/api/v1/financial-settlement/{sid}/odoo-journal-entry"

        _u_view, h_view = _make_user_with_perms(
            db_session, "FS_VIEW_ONLY", "fs_view_only", ["financial_settlement.view"]
        )
        _u_exp, h_exp = _make_user_with_perms(
            db_session, "EXP_ONLY", "exp_only", ["reports.export"]
        )
        _u_both, h_both = _make_user_with_perms(
            db_session, "FS_EXPORTER", "fs_exporter", ["financial_settlement.view", "reports.export"]
        )
        _u_admin, h_admin = _make_user_with_perms(
            db_session, "ADMIN", "fs_admin", [], is_admin=True
        )

        # Unauthenticated -> 401
        assert client.get(csv_url).status_code == 401
        assert client.get(excel_url).status_code == 401

        # Calculated status: both-perms user gets 409 (not 403); single-perm users get 403
        assert client.get(csv_url, headers=h_view).status_code == 403
        assert client.get(excel_url, headers=h_view).status_code == 403
        assert client.get(preview_url, headers=h_view).status_code == 200

        assert client.get(csv_url, headers=h_exp).status_code == 403
        assert client.get(excel_url, headers=h_exp).status_code == 403
        assert client.get(preview_url, headers=h_exp).status_code == 403

        assert client.get(csv_url, headers=h_both).status_code == 409
        assert client.get(excel_url, headers=h_both).status_code == 409

        # Approve settlement -> both-perms and ADMIN get 200; single-perm users still get 403
        settlement.status = "Approved"
        db_session.commit()

        assert client.get(csv_url, headers=h_view).status_code == 403
        assert client.get(excel_url, headers=h_view).status_code == 403
        assert client.get(preview_url, headers=h_view).status_code == 200

        assert client.get(csv_url, headers=h_exp).status_code == 403
        assert client.get(excel_url, headers=h_exp).status_code == 403

        assert client.get(csv_url, headers=h_both).status_code == 200
        assert client.get(excel_url, headers=h_both).status_code == 200

        assert client.get(csv_url, headers=h_admin).status_code == 200
        assert client.get(excel_url, headers=h_admin).status_code == 200
    finally:
        invalidate_permission_cache()

