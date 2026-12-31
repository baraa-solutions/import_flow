from datetime import datetime, date
from decimal import Decimal
from typing import Optional, Dict, Any, List
import io
import csv
from sqlalchemy.orm import Session
from fastapi import HTTPException
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from .model import LandedCostSettlementRecord, CLEARANCE_CATEGORY_ODOO
from .schemas import (
    OdooJournalLineItem,
    OdooJournalEntryResponse,
    OdooExportConfig,
)
from modules.import_files.model import ImportFile
from modules.common import enum_codes
from modules.common.decimal_money import q_money, to_decimal
from modules.common.excel_safe import escape_excel_cell
from .validators import (
    JOURNAL_BALANCE_TOLERANCE_EGP,
    build_customs_local_estimate_error,
    ensure_customs_not_local_estimate,
    ensure_journal_balanced,
    ensure_settlement_approved,
)
from .landed_cost_engine_service import is_seller_paid_expense
from .repository import get_settlement_by_id


CLEARANCE_PREFIX = "Clearance / "


# Legacy Arabic label fallback mapping for historical unmigrated clearance rows
_LEGACY_ARABIC_CATEGORY_MAP: Dict[str, str] = {
    "جمارك": "Customs",
    "ضرائب": "Customs",
    "نولون": "Freight",
    "تخليص": "Clearance",
    "نقل": "Transport",
    "ارضيات": "Demurrage",
    "أرضيات": "Demurrage",
    "غرامات": "Demurrage",
    "تعديل": "Price_Adjustment",
    "فرق": "Price_Adjustment",
}


def classify_odoo_cost_category(category: str) -> str:
    """Odoo cost bucket of an expense category. Code-first classification for broker categories (ACC2-T02):
    CLEARANCE_EXPENSE_CATEGORY codes or labels map to Clearance / Demurrage; any Clearance / <body not a code>
    maps to Clearance; keyword chain only for other free text."""
    text = (category or "").strip()
    if text.startswith(CLEARANCE_PREFIX):
        body = text[len(CLEARANCE_PREFIX):].strip()
        norm = enum_codes.normalize(enum_codes.CLEARANCE_EXPENSE_CATEGORY, body)
        if enum_codes.is_code(enum_codes.CLEARANCE_EXPENSE_CATEGORY, norm):
            return CLEARANCE_CATEGORY_ODOO[norm]
        return "Clearance"

    norm = enum_codes.normalize(enum_codes.CLEARANCE_EXPENSE_CATEGORY, text)
    if enum_codes.is_code(enum_codes.CLEARANCE_EXPENSE_CATEGORY, norm):
        return CLEARANCE_CATEGORY_ODOO[norm]

    upper_text = text.upper()
    if upper_text in CLEARANCE_CATEGORY_ODOO:
        return CLEARANCE_CATEGORY_ODOO[upper_text]

    cat_lower = text.lower()
    if (
        "customs" in cat_lower
        or "duty" in cat_lower
        or "vat" in cat_lower
        or cat_lower == "taxes"
        or "schedule tax" in cat_lower
    ):
        return "Customs"
    if "freight" in cat_lower or "shipping" in cat_lower:
        return "Freight"
    if "broker" in cat_lower or "clearance" in cat_lower:
        return "Clearance"
    if "transport" in cat_lower or "truck" in cat_lower:
        return "Transport"
    if "demurrage" in cat_lower or "storage" in cat_lower:
        return "Demurrage"
    if "adjustment" in cat_lower or "price" in cat_lower:
        return "Price_Adjustment"

    # Backward compatibility: check isolated legacy Arabic dictionary
    for ar_key, mapped_cat in _LEGACY_ARABIC_CATEGORY_MAP.items():
        if ar_key in cat_lower:
            return mapped_cat

    return "Other"

def generate_odoo_journal_entry_service(
    db: Session,
    settlement_id: int,
    config: Optional[OdooExportConfig] = None,
) -> OdooJournalEntryResponse:
    """
    Generates a balanced, double-entry Journal Entry for Odoo / ERP systems.
    Captures:
    1. Foreign Supplier Goods (FOB)
    2. Actual Freight (Sea/Air/Land)
    3. Customs Clearance Brokerage Invoice
    4. Inland Transport Invoice
    5. Customs Duty & Official Taxes Claim
    6. Demurrage & Storage Expenses
    7. Price Adjustment Penalties & Other Import Costs
    """
    if config is None:
        config = OdooExportConfig()

    settlement = get_settlement_by_id(db, settlement_id)

    if not settlement:
        raise HTTPException(status_code=404, detail="سجل التسوية المالية غير موجود.")

    ensure_customs_not_local_estimate(db, settlement.import_file_id)
    from modules.customs_clearance.validators import DUTY_SOURCE_LOCAL_ESTIMATE
    for exp in (settlement.expense_invoices or []):
        if isinstance(exp, dict) and exp.get("duty_source") == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise build_customs_local_estimate_error(exp.get("invoice_no"), settlement.import_file_id)

    imp_file = db.query(ImportFile).filter(
        ImportFile.import_file_id == settlement.import_file_id,
        ImportFile.is_active == True,
    ).first()

    file_code = imp_file.import_file_code if imp_file else f"IMP-FILE-{settlement.import_file_id}"
    company_name = imp_file.company_name if imp_file else "الشركة المستوردة"
    supplier_name = imp_file.supplier_name if imp_file else "المورد الأجنبي"
    project_name = getattr(imp_file, "project_names", None) or getattr(imp_file, "project_name", None) or f"Project-{file_code}"

    entry_date = settlement.created_at.strftime("%Y-%m-%d") if settlement.created_at else date.today().strftime("%Y-%m-%d")
    ref_string = f"{file_code} / {settlement.settlement_code}"

    lines: List[OdooJournalLineItem] = []

    expense_invoices = settlement.expense_invoices or []

    # ACC2-T13: Calculate tax aggregates for tax-aware accounting (pure Decimal + ROUND_HALF_UP)
    total_customs_vat_dec = Decimal("0")
    total_vendor_vat_dec = Decimal("0")
    if config.import_vat_recoverable:
        for exp in expense_invoices:
            if is_seller_paid_expense(exp, incoterm=settlement.incoterm_code):
                continue
            from .service import row_amount_egp  # no fabricated 1.0 rate for foreign-currency rows

            amt_dec = to_decimal(row_amount_egp(exp))
            if amt_dec == 0:
                continue
            duty_comp = exp.get("duty_component")
            # Schedule Tax (ضريبة الجدول) is non-recoverable; only customs VAT (vat_amount)
            # is recoverable customs input VAT, and must not also add vat_amount_egp.
            if duty_comp == "vat_amount":
                total_customs_vat_dec += amt_dec
            elif duty_comp == "schedule_tax_amount":
                continue
            else:
                v_vat_dec = to_decimal(exp.get("vat_amount_egp"))
                if v_vat_dec > 0:
                    total_vendor_vat_dec += v_vat_dec

    total_vat_input_dec = q_money(total_customs_vat_dec + total_vendor_vat_dec)
    total_vat_input = float(total_vat_input_dec)

    # 1. DEBIT: Total Landed Cost (net of recoverable VAT if flagged) -> Inventory Valuation Account
    # EPIC-CUST-VAL: Check for Customs Valuation Uplift
    from modules.customs_clearance.model import CustomsClearanceRecord
    clearance = db.query(CustomsClearanceRecord).filter(
        CustomsClearanceRecord.import_file_id == settlement.import_file_id,
        CustomsClearanceRecord.is_active == True,
    ).order_by(CustomsClearanceRecord.customs_clearance_id.desc()).first()

    uplift_duty_addition_dec = Decimal("0")
    if clearance and getattr(clearance, "is_valuation_uplifted", False):
        assessed_cif_dec = (
            to_decimal(getattr(clearance, "customs_assessed_cif_egp", None))
            or to_decimal(getattr(clearance, "cif_base_amount", None))
        )
        uplift_amt_dec = to_decimal(getattr(clearance, "valuation_uplift_amount_egp", None))
        if assessed_cif_dec > 0 and uplift_amt_dec > 0:
            from .service import row_amount_egp
            total_customs_exp_dec = sum(
                (
                    to_decimal(row_amount_egp(exp))
                    for exp in expense_invoices
                    if not is_seller_paid_expense(exp, incoterm=settlement.incoterm_code)
                    and classify_odoo_cost_category(exp.get("category") or "") == "Customs"
                ),
                Decimal("0"),
            )
            net_customs_in_landed_dec = total_customs_exp_dec - (
                total_customs_vat_dec if config.import_vat_recoverable else Decimal("0")
            )
            if net_customs_in_landed_dec > 0:
                uplift_ratio_dec = min(Decimal("1"), uplift_amt_dec / assessed_cif_dec)
                uplift_duty_addition_dec = q_money(net_customs_in_landed_dec * uplift_ratio_dec)

    total_landed_cost_dec = q_money(settlement.total_landed_cost_egp)
    inventory_debit_dec = q_money(
        total_landed_cost_dec - (total_vat_input_dec if config.import_vat_recoverable else Decimal("0"))
    )
    inventory_debit = float(inventory_debit_dec)
    uplift_duty_addition = float(uplift_duty_addition_dec)
    if uplift_duty_addition_dec > 0 and inventory_debit_dec > uplift_duty_addition_dec:
        base_inventory_debit = float(q_money(inventory_debit_dec - uplift_duty_addition_dec))
        lines.append(
            OdooJournalLineItem(
                account_code=config.inventory_account_code,
                account_name=config.inventory_account_name,
                partner_name=company_name,
                label=f"إثبات تكلفة وصول الشحنة الأساسية (Base Landed Cost) - ملف {file_code}",
                debit=base_inventory_debit,
                credit=0.0,
                currency="EGP",
                analytic_account=project_name,
                cost_category="Goods",
            )
        )
        lines.append(
            OdooJournalLineItem(
                account_code=config.inventory_account_code,
                account_name=config.inventory_account_name,
                partner_name=company_name,
                label=f"إضافة تكلفة وصول - ضرائب ورسوم تحسين السعر الجمركي (Landed Cost Addition - Valuation Uplift) - ملف {file_code}",
                debit=uplift_duty_addition,
                credit=0.0,
                currency="EGP",
                analytic_account=project_name,
                cost_category="Customs",
            )
        )
    else:
        lines.append(
            OdooJournalLineItem(
                account_code=config.inventory_account_code,
                account_name=config.inventory_account_name,
                partner_name=company_name,
                label=f"إثبات تكلفة وصول الشحنة الإجمالية (Landed Cost) - ملف {file_code}",
                debit=inventory_debit,
                credit=0.0,
                currency="EGP",
                analytic_account=project_name,
                cost_category="Goods",
            )
        )

    # 1b. Recoverable Import & Vendor VAT Input (ACC2-T13)
    # Debit when positive; credit when negative (downward VAT adjustment) to keep double-entry balanced.
    if config.import_vat_recoverable and total_vat_input != 0:
        lines.append(
            OdooJournalLineItem(
                account_code=config.vat_input_account_code,
                account_name=config.vat_input_account_name,
                partner_name="مصلحة الضرائب المصرية",
                label=f"ضريبة القيمة المضافة مدخلات قابلة للخصم (VAT Input) - ملف {file_code}",
                debit=total_vat_input if total_vat_input > 0 else 0.0,
                credit=-total_vat_input if total_vat_input < 0 else 0.0,
                currency="EGP",
                analytic_account=project_name,
                cost_category="Tax",
            )
        )

    # 2. CREDIT: Foreign Supplier Payable (Commercial Invoice / FOB Value) - Account 401
    # Strictly recorded at actual commercial invoice value without any valuation uplift distortion
    total_fob_egp = float(q_money(settlement.total_fob_egp))
    if total_fob_egp > 0:
        lines.append(
            OdooJournalLineItem(
                account_code=config.supplier_account_code,
                account_name=f"موردون خارجيون - {supplier_name}",
                partner_name=supplier_name,
                label=f"قيمة بضاعة الفاتورة التجارية للمورد (Commercial Invoice) - المورد {supplier_name}",
                debit=0.0,
                credit=total_fob_egp,
                currency="EGP",
                analytic_account=project_name,
                cost_category="Goods",
            )
        )

    # 3. CREDIT: Breakdown of Actual Expense Invoices
    # Categorizes freight, customs, clearance, transport, demurrage, and adjustments. Seller-paid rows are left
    # out exactly like the engine leaves them out of the debited landed cost (FS-14).
    for exp in expense_invoices:
        if is_seller_paid_expense(exp, incoterm=settlement.incoterm_code):
            continue
        category = (exp.get("category") or "Other").strip()
        provider = (exp.get("provider_name") or "مقدم الخدمة").strip()
        inv_no = (exp.get("invoice_no") or "N/A").strip()
        from .service import row_amount_egp  # no fabricated 1.0 rate for foreign-currency rows

        amount_egp_dec = to_decimal(row_amount_egp(exp))

        if amount_egp_dec == 0:
            continue

        wht_amt_dec = q_money(exp.get("wht_amount_egp"))
        if wht_amt_dec > 0:
            from modules.common.errors import CodedHTTPException
            from modules.common.withholding_tax import foreign_error
            from modules.external_service_providers.model import ExternalServiceProvider

            master = None
            if exp.get("provider_id"):
                master = db.get(ExternalServiceProvider, exp["provider_id"])
            elif exp.get("provider_name"):
                name = str(exp.get("provider_name") or "").strip()
                if name:
                    matches = (
                        db.query(ExternalServiceProvider)
                        .filter(
                            ExternalServiceProvider.partner_name == name,
                            ExternalServiceProvider.is_active.is_(True),
                        )
                        .limit(2)
                        .all()
                    )
                    if len(matches) == 1:
                        master = matches[0]
            if master is not None and master.is_foreign:
                raise foreign_error()
            if exp.get("is_foreign"):
                raise foreign_error()
            effective_subject = exp.get("wht_subject")
            if effective_subject is None and master is not None:
                effective_subject = master.wht_subject
            if effective_subject is False:
                raise CodedHTTPException(
                    422,
                    "WHT_VAT_INVALID",
                    f"لا يجوز تصدير خصم من المنبع لمورد غير خاضع ({inv_no}).",
                )
        # A negative row (downward recalculation adjustment) reduces the payable: posted as a debit.
        debit_egp_dec = -amount_egp_dec if amount_egp_dec < 0 else Decimal("0")
        if wht_amt_dec > 0 and amount_egp_dec > 0:
            raw_net = exp.get("net_payable_egp")
            net_payable_dec = (
                q_money(raw_net)
                if raw_net is not None and to_decimal(raw_net) != 0
                else q_money(amount_egp_dec - wht_amt_dec)
            )
            credit_egp_dec = net_payable_dec
        else:
            credit_egp_dec = amount_egp_dec if amount_egp_dec > 0 else Decimal("0")

        debit_egp = float(debit_egp_dec)
        credit_egp = float(credit_egp_dec)
        wht_amt = float(wht_amt_dec)

        cost_cat = classify_odoo_cost_category(category)
        if cost_cat == "Freight":
            acct_code = config.freight_account_code
            acct_name = f"موردو خدمات الشحن والنولون - {provider}"
            desc_label = f"فاتورة نولون شحن رقم {inv_no} - شركة {provider}"
        elif cost_cat == "Customs":
            acct_code = config.customs_authority_account_code
            acct_name = f"مصلحة الجمارك والضرائب - {provider}"
            desc_label = f"مطالبة جمركية ورسوم إقرار 46 رقم {inv_no} - {provider}"
        elif cost_cat == "Clearance":
            acct_code = config.customs_broker_account_code
            acct_name = f"مستخلصو الجمارك والأتعاب - {provider}"
            desc_label = f"أتعاب ومصاريف تخليص جمركي فاتورة {inv_no} - {provider}"
        elif cost_cat == "Transport":
            acct_code = config.transport_account_code
            acct_name = f"مقاولو النقل الداخلي - {provider}"
            desc_label = f"فاتورة نقل داخلي وتعتيق رقم {inv_no} - {provider}"
        elif cost_cat == "Demurrage":
            acct_code = config.demurrage_account_code
            acct_name = f"غرامات أرضيات وتأخير حاويات - {provider}"
            desc_label = f"غرامات أرضيات وتأخير حاويات فاتورة {inv_no} - {provider}"
        elif cost_cat == "Price_Adjustment":
            acct_code = config.price_adjustment_account_code
            acct_name = f"فروق وغرامات تسوية أسعار - {provider}"
            desc_label = f"غرامة وفروق تسوية قيمة استيرادية رقم {inv_no} - {provider}"
        else:
            acct_code = config.other_expenses_account_code
            acct_name = f"مصروفات استيراد متنوعة - {provider}"
            desc_label = f"مصروفات استيرادية {enum_codes.label_en(enum_codes.CLEARANCE_EXPENSE_CATEGORY, category)} فاتورة {inv_no} - {provider}"

        if wht_amt > 0 and credit_egp > 0:
            desc_label = f"{desc_label} (صافي بعد استقطاع ضريبة أرباح {wht_amt:,.2f})"

        # amount_currency is the foreign amount: the currency column names that currency (Odoo semantics).
        inv_currency = (exp.get("currency") or "EGP").upper()
        # Odoo: amount_currency carries the sign of the line balance (credit = negative, debit = positive).
        fx_abs_dec = abs(q_money(exp.get("amount_fx")))
        amount_currency = (
            float(fx_abs_dec if debit_egp_dec > 0 else -fx_abs_dec)
            if inv_currency != "EGP" and fx_abs_dec
            else None
        )
        lines.append(
            OdooJournalLineItem(
                account_code=acct_code,
                account_name=acct_name,
                partner_name=provider,
                label=desc_label,
                debit=debit_egp,
                credit=credit_egp,
                currency=inv_currency if amount_currency else "EGP",
                amount_currency=amount_currency,
                analytic_account=project_name,
                cost_category=cost_cat,
            )
        )

        if wht_amt > 0 and credit_egp > 0:
            lines.append(
                OdooJournalLineItem(
                    account_code=config.wht_payable_account_code,
                    account_name=config.wht_payable_account_name,
                    partner_name="مصلحة الضرائب المصرية - خصم وتحصيل",
                    label=f"ضريبة خصم وتحصيل من المنبع مستحقة عن فاتورة {inv_no} - {provider}",
                    debit=0.0,
                    credit=wht_amt,
                    currency="EGP",
                    analytic_account=project_name,
                    cost_category="Tax",
                )
            )

    # Balance Calculation (pure Decimal + ROUND_HALF_UP)
    total_debit_dec = q_money(sum((to_decimal(l.debit) for l in lines), Decimal("0")))
    total_credit_dec = q_money(sum((to_decimal(l.credit) for l in lines), Decimal("0")))
    diff_dec = q_money(abs(total_debit_dec - total_credit_dec))
    total_debit = float(total_debit_dec)
    total_credit = float(total_credit_dec)
    diff = float(diff_dec)
    is_balanced = (diff_dec <= to_decimal(JOURNAL_BALANCE_TOLERANCE_EGP))

    return OdooJournalEntryResponse(
        settlement_id=settlement.settlement_id,
        settlement_code=settlement.settlement_code,
        import_file_code=file_code,
        company_name=company_name,
        supplier_name=supplier_name,
        project_name=project_name,
        entry_date=entry_date,
        journal_name="Miscellaneous Operations / Vendor Bills",
        reference=ref_string,
        total_debit=total_debit,
        total_credit=total_credit,
        is_balanced=is_balanced,
        difference=diff,
        lines=lines,
        items_breakdown=settlement.item_landed_costs or [],
    )

def export_odoo_csv_service(
    db: Session,
    settlement_id: int,
    config: Optional[OdooExportConfig] = None,
) -> str:
    """
    Exports a clean CSV file strictly formatted for Odoo 15/16/17/18 `account.move` and `account.move.line` import.
    """
    if config is None:
        config = OdooExportConfig()
    journal_code = escape_excel_cell((config.journal_code or "").strip() or "MISC")

    settlement = get_settlement_by_id(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=404, detail="سجل التسوية المالية غير موجود.")

    ensure_customs_not_local_estimate(db, settlement.import_file_id)
    from modules.customs_clearance.validators import DUTY_SOURCE_LOCAL_ESTIMATE
    for exp in (settlement.expense_invoices or []):
        if isinstance(exp, dict) and exp.get("duty_source") == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise build_customs_local_estimate_error(exp.get("invoice_no"), settlement.import_file_id)
    ensure_settlement_approved(settlement)

    entry = generate_odoo_journal_entry_service(db, settlement_id, config=config)
    ensure_journal_balanced(entry)
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    # Standard Odoo Move Import Header
    writer.writerow([
        "id",
        "date",
        "ref",
        "journal_id/code",
        "line_ids/account_id/code",
        "line_ids/partner_id/name",
        "line_ids/name",
        "line_ids/debit",
        "line_ids/credit",
        "line_ids/currency_id/name",
        "line_ids/amount_currency",
        "line_ids/analytic_distribution",
    ])

    move_id_ref = f"importflow_settlement_{entry.settlement_id}"

    for idx, line in enumerate(entry.lines):
        analytic_str = f"{entry.project_name}" if entry.project_name else ""
        writer.writerow([
            move_id_ref if idx == 0 else "",
            entry.entry_date if idx == 0 else "",
            entry.reference if idx == 0 else "",
            journal_code if idx == 0 else "",
            line.account_code,
            line.partner_name,
            line.label,
            f"{line.debit:.2f}" if line.debit > 0 else "0.00",
            f"{line.credit:.2f}" if line.credit > 0 else "0.00",
            line.currency,
            f"{line.amount_currency:.2f}" if line.amount_currency else "",
            analytic_str,
        ])

    return output.getvalue()

def export_odoo_excel_service(
    db: Session,
    settlement_id: int,
    config: Optional[OdooExportConfig] = None,
) -> bytes:
    """
    Generates a beautifully formatted, bilingual Excel Workbook for Accounting and Audit.
    Contains:
    - Sheet 1: Odoo Import Format (account.move)
    - Sheet 2: Accounting Journal Voucher (قيد اليومية المزدوج التفصيلي)
    - Sheet 3: Item Landed Cost Breakdown (تكلفة وصول الأصناف)
    """
    if config is None:
        config = OdooExportConfig()
    journal_code = escape_excel_cell((config.journal_code or "").strip() or "MISC")

    settlement = get_settlement_by_id(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=404, detail="سجل التسوية المالية غير موجود.")

    ensure_customs_not_local_estimate(db, settlement.import_file_id)
    from modules.customs_clearance.validators import DUTY_SOURCE_LOCAL_ESTIMATE
    for exp in (settlement.expense_invoices or []):
        if isinstance(exp, dict) and exp.get("duty_source") == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise build_customs_local_estimate_error(exp.get("invoice_no"), settlement.import_file_id)
    ensure_settlement_approved(settlement)

    entry = generate_odoo_journal_entry_service(db, settlement_id, config=config)
    ensure_journal_balanced(entry)
    wb = openpyxl.Workbook()

    # Define Colors & Styles
    header_fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid") # Flat Charcoal
    debit_fill = PatternFill(start_color="E8F8F5", end_color="E8F8F5", fill_type="solid") # Soft Emerald
    credit_fill = PatternFill(start_color="FEF9E7", end_color="FEF9E7", fill_type="solid") # Soft Amber
    total_fill = PatternFill(start_color="3498DB", end_color="3498DB", fill_type="solid") # Flat Cobalt

    font_header = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    font_bold = Font(name="Arial", size=10, bold=True)
    font_regular = Font(name="Arial", size=10)
    font_total = Font(name="Arial", size=11, bold=True, color="FFFFFF")

    thin_border = Border(
        left=Side(style="thin", color="CCCCCC"),
        right=Side(style="thin", color="CCCCCC"),
        top=Side(style="thin", color="CCCCCC"),
        bottom=Side(style="thin", color="CCCCCC"),
    )
    thick_bottom = Border(bottom=Side(style="double", color="000000"), top=Side(style="thin", color="000000"))

    # ==========================================
    # SHEET 1: ODOO IMPORT SHEET
    # ==========================================
    ws_odoo = wb.active
    ws_odoo.title = "Odoo_GL_Import"

    headers_odoo = [
        "id", "date", "ref", "journal_id/code",
        "line_ids/account_id/code", "line_ids/partner_id/name",
        "line_ids/name", "line_ids/debit", "line_ids/credit",
        "line_ids/currency_id/name", "line_ids/amount_currency",
        "line_ids/analytic_distribution"
    ]
    ws_odoo.append(headers_odoo)
    for col_idx in range(1, len(headers_odoo) + 1):
        cell = ws_odoo.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center", vertical="center")

    move_id_ref = f"importflow_settlement_{entry.settlement_id}"
    for idx, line in enumerate(entry.lines):
        ws_odoo.append([
            move_id_ref if idx == 0 else "",
            entry.entry_date if idx == 0 else "",
            entry.reference if idx == 0 else "",
            journal_code if idx == 0 else "",
            line.account_code,
            line.partner_name,
            line.label,
            line.debit,
            line.credit,
            line.currency,
            line.amount_currency or "",
            entry.project_name or "",
        ])
        row_idx = idx + 2
        for c in range(1, len(headers_odoo) + 1):
            c_cell = ws_odoo.cell(row=row_idx, column=c)
            c_cell.font = font_regular
            c_cell.border = thin_border
            if c in (8, 9):
                c_cell.number_format = "#,##0.00"

    # ==========================================
    # SHEET 2: ACCOUNTING JOURNAL VOUCHER (سند قيد اليومية)
    # ==========================================
    ws_voucher = wb.create_sheet(title="Accounting_Voucher")
    ws_voucher.views.sheetView[0].rightToLeft = True

    # Title Block
    ws_voucher.merge_cells("A1:G1")
    title_cell = ws_voucher.cell(row=1, column=1, value=f"سند قيد إقفال وتكلفة وصول الاستيراد (Import Landed Cost Journal Voucher)")
    title_cell.font = Font(name="Arial", size=14, bold=True, color="FFFFFF")
    title_cell.fill = header_fill
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws_voucher.row_dimensions[1].height = 30

    # Meta Info Box
    meta_info = [
        ("رقم ملف الشحنة:", entry.import_file_code, "رقم قيد التسوية:", entry.settlement_code),
        ("الشركة المستوردة:", entry.company_name, "المورد الأجنبي:", entry.supplier_name),
        ("تاريخ القيد:", entry.entry_date, "المشروع / مركز التكلفة:", entry.project_name or "N/A"),
    ]
    for r_i, (k1, v1, k2, v2) in enumerate(meta_info, start=3):
        ws_voucher.cell(row=r_i, column=1, value=k1).font = font_bold
        ws_voucher.cell(row=r_i, column=2, value=v1).font = font_regular
        ws_voucher.cell(row=r_i, column=4, value=k2).font = font_bold
        ws_voucher.cell(row=r_i, column=5, value=v2).font = font_regular

    # Table Headers
    t_headers = ["رقم الحساب", "اسم الحساب الدفتري", "الجهة / الطرف (Partner)", "شرح وتفاصيل القيد (Label)", "مدين (Debit EGP)", "دائن (Credit EGP)", "تصنيف المصروف"]
    start_r = 7
    for c_i, h in enumerate(t_headers, start=1):
        c = ws_voucher.cell(row=start_r, column=c_i, value=h)
        c.fill = header_fill
        c.font = font_header
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws_voucher.row_dimensions[start_r].height = 24

    cur_r = start_r + 1
    for line in entry.lines:
        ws_voucher.cell(row=cur_r, column=1, value=line.account_code).alignment = Alignment(horizontal="center")
        ws_voucher.cell(row=cur_r, column=2, value=line.account_name)
        ws_voucher.cell(row=cur_r, column=3, value=line.partner_name)
        ws_voucher.cell(row=cur_r, column=4, value=line.label)

        d_cell = ws_voucher.cell(row=cur_r, column=5, value=line.debit if line.debit > 0 else "")
        d_cell.number_format = "#,##0.00"
        if line.debit > 0:
            d_cell.fill = debit_fill

        c_cell = ws_voucher.cell(row=cur_r, column=6, value=line.credit if line.credit > 0 else "")
        c_cell.number_format = "#,##0.00"
        if line.credit > 0:
            c_cell.fill = credit_fill

        ws_voucher.cell(row=cur_r, column=7, value=line.cost_category).alignment = Alignment(horizontal="center")

        for col_x in range(1, 8):
            ws_voucher.cell(row=cur_r, column=col_x).border = thin_border
            ws_voucher.cell(row=cur_r, column=col_x).font = font_regular

        cur_r += 1

    # Totals Row
    ws_voucher.cell(row=cur_r, column=1, value="الإجمالي العام والمتوازن").font = font_total
    ws_voucher.cell(row=cur_r, column=1).fill = total_fill
    ws_voucher.merge_cells(start_row=cur_r, start_column=1, end_row=cur_r, end_column=4)

    tot_d = ws_voucher.cell(row=cur_r, column=5, value=entry.total_debit)
    tot_d.font = font_total
    tot_d.fill = total_fill
    tot_d.number_format = "#,##0.00"
    tot_d.border = thick_bottom

    tot_c = ws_voucher.cell(row=cur_r, column=6, value=entry.total_credit)
    tot_c.font = font_total
    tot_c.fill = total_fill
    tot_c.number_format = "#,##0.00"
    tot_c.border = thick_bottom

    status_str = "🟢 متوازن 100%" if entry.is_balanced else f"🔴 غير متوازن (فرق: {entry.difference:.2f})"
    ws_voucher.cell(row=cur_r, column=7, value=status_str).font = font_total
    ws_voucher.cell(row=cur_r, column=7).fill = total_fill
    ws_voucher.cell(row=cur_r, column=7).alignment = Alignment(horizontal="center")

    # ==========================================
    # SHEET 3: ITEM LANDED COSTS BREAKDOWN
    # ==========================================
    ws_items = wb.create_sheet(title="Items_Landed_Cost")
    ws_items.views.sheetView[0].rightToLeft = True

    i_headers = [
        "كود الصنف", "اسم الصنف", "الكمية", "تكلفة FOB للوحدة", "إجمالي FOB",
        "نصيب النولون", "نصيب الجمارك", "نصيب التخليص", "نصيب النقل", "مصروفات أخرى",
        "إجمالي تكلفة الصنف", "تكلفة الوحدة النهائية", "معامل الزيادة (Markup)"
    ]
    ws_items.append(i_headers)
    for c_idx in range(1, len(i_headers) + 1):
        cell = ws_items.cell(row=1, column=c_idx)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for idx, itm in enumerate(entry.items_breakdown, start=2):
        ws_items.append([
            itm.get("item_code", ""),
            itm.get("item_name", ""),
            itm.get("qty", 1),
            itm.get("fob_unit_egp", 0.0),
            itm.get("fob_total_egp", 0.0),
            itm.get("allocated_freight_egp", 0.0),
            itm.get("allocated_customs_egp", 0.0),
            itm.get("allocated_clearance_egp", 0.0),
            itm.get("allocated_transport_egp", 0.0),
            itm.get("allocated_other_egp", 0.0),
            itm.get("total_landed_cost_egp", 0.0),
            itm.get("unit_landed_cost_egp", 0.0),
            itm.get("markup_factor", 1.0),
        ])
        for c_x in range(1, len(i_headers) + 1):
            cell = ws_items.cell(row=idx, column=c_x)
            cell.font = font_regular
            cell.border = thin_border
            if c_x in range(4, 13):
                cell.number_format = "#,##0.00"

    # Auto-adjust column widths on all sheets
    for ws in [ws_odoo, ws_voucher, ws_items]:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                max_len = max(max_len, len(val))
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def odoo_export_filename(db: Session, settlement_id: int, kind: str) -> str:
    """Download file name built from the import file business code, never the DB id (FS-15)."""
    import re

    settlement = get_settlement_by_id(db, settlement_id)
    if not settlement:
        raise HTTPException(status_code=404, detail="سجل التسوية المالية غير موجود.")

    ensure_customs_not_local_estimate(db, settlement.import_file_id)
    from modules.customs_clearance.validators import DUTY_SOURCE_LOCAL_ESTIMATE
    for exp in (settlement.expense_invoices or []):
        if isinstance(exp, dict) and exp.get("duty_source") == DUTY_SOURCE_LOCAL_ESTIMATE:
            raise build_customs_local_estimate_error(exp.get("invoice_no"), settlement.import_file_id)
    imp_file = db.query(ImportFile).filter(ImportFile.import_file_id == settlement.import_file_id).first()
    code = (imp_file.import_file_code if imp_file and imp_file.import_file_code else settlement.settlement_code)
    safe_code = re.sub(r"[^A-Za-z0-9_.-]+", "_", code)
    if kind == "csv":
        return f"odoo_landed_cost_settlement_{safe_code}.csv"
    return f"accounting_landed_cost_voucher_{safe_code}.xlsx"
