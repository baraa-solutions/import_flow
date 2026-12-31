"""
Service Layer for Logistics Service Invoices & Payments (LSI)
=============================================================
Orchestrates business logic, auto-prefill, container locking,
insurance calculations, advance settlements, and invoice knock-offs.
"""

from __future__ import annotations

from datetime import datetime, date, timezone
from decimal import Decimal
from typing import List, Optional, Tuple, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.decimal_money import ZERO, q_money, to_decimal

from modules.logistics_invoices.model import (
    LogisticsServiceInvoice,
    LogisticsInvoiceLine,
    LogisticsInvoiceContainer,
    InsurancePolicy,
    ClearanceAdvancePayment,
    ClearanceAdvanceSettlement,
    LogisticsPaymentVoucher,
    InvoiceKnockoff,
)
from modules.logistics_invoices.repository import LogisticsInvoicesRepository
from modules.logistics_invoices.validators import LogisticsInvoicesValidator
from modules.logistics_invoices.schemas import (
    LogisticsInvoiceCreate,
    LogisticsInvoiceLineCreate,
    LogisticsInvoiceUpdate,
    InsurancePolicyCreate,
    InsurancePolicyUpdate,
    InsurancePolicyClaimCreate,
    ClearanceAdvancePaymentCreate,
    ClearanceAdvanceSettlementCreate,
    LogisticsPaymentVoucherCreate,
    PartnerBalanceCardResponse,
    AgingBucket,
    ContainerLockStatusResponse,
    ContainerLockStatusItem,
    ThreeWayMatchResponse,
    ThreeWayMatchItem,
    PrefillLinesResponse,
    PrefillLineItem,
    InsurancePreviewResponse,
    PartnerLedgerResponse,
    PartnerLedgerEntrySchema,
    WhtForm41ReportResponse,
    WhtForm41RecordSchema,
    InsurancePolicyClaimStatusUpdate,
)
from modules.import_files.model import ImportFile
from modules.currencies.model import Currency, ExchangeRate


def _reprice_invoice(db, invoice: LogisticsServiceInvoice, partner, payload) -> None:
    """Recompute changed financial inputs. Never accept a client-authored net or deduction."""
    from modules.common.errors import CodedHTTPException
    from modules.common.withholding_tax import amounts, clearance_rate, resolve_subject, taxable_base
    from modules.financial_settlement.landed_cost_engine_service import cairo_date, cairo_today

    requested = payload.wht_subject if payload.wht_subject is not None else invoice.wht_subject
    claimed = bool(payload.wht_deducted or payload.wht_amount or any(
        line.wht_rate or line.wht_amount for line in (payload.lines or ())
    ))
    subject = resolve_subject(partner, requested, claimed=claimed)
    included = bool(invoice.vat_included)
    total, vat = to_decimal(invoice.total_amount_egp), to_decimal(invoice.vat_amount)
    taxable_base(total, included, vat, subject=subject)
    lines = invoice.lines
    if lines:
        if (sum((to_decimal(line.amount_egp) for line in lines), ZERO) != total
                or sum((to_decimal(line.vat_amount) for line in lines), ZERO) != vat):
            raise CodedHTTPException(422, "WHT_VAT_INVALID", "يجب أن يطابق إجمالي المبلغ والضريبة مجموع بنود الفاتورة.")
        withheld = ZERO
        for line in lines:
            taxable = subject and line.tax_type != "government_fee"
            rate = to_decimal(line.wht_rate) if taxable else ZERO
            if taxable and not rate and to_decimal(line.amount_egp) > ZERO:
                rate = clearance_rate(db, cairo_date(invoice.invoice_date) or cairo_today(), invoice.invoice_number)
            tax = amounts(line.amount_egp, included, line.vat_amount, taxable, rate)
            line.wht_rate = rate
            line.wht_amount = tax.withheld
            line.net_amount_egp = tax.net
            withheld += tax.withheld
    else:
        rate = clearance_rate(db, cairo_date(invoice.invoice_date) or cairo_today(), invoice.invoice_number) if subject else ZERO
        withheld = amounts(total, included, vat, subject, rate).withheld

    invoice.wht_subject = subject
    invoice.wht_deducted = withheld > ZERO
    invoice.wht_amount = withheld
    invoice.net_payable_egp = q_money(total + (ZERO if included else vat) - withheld)
    invoice.remaining_amount_egp = q_money(invoice.net_payable_egp - to_decimal(invoice.paid_amount_egp))


class LogisticsInvoicesService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = LogisticsInvoicesRepository(db)
        self.validator = LogisticsInvoicesValidator(db)

    # ========================================================================
    # CBE Exchange Rate Helper
    # ========================================================================

    def get_cbe_exchange_rate(self, currency_code: str, target_date: Optional[date] = None) -> Optional[float]:
        if currency_code.upper() in ["EGP", "LE"]:
            return 1.0

        q = (
            self.db.query(ExchangeRate)
            .join(Currency, ExchangeRate.currency_id == Currency.currency_id)
            .filter(
                Currency.currency_code == currency_code.upper(),
                ExchangeRate.is_active == True,
            )
        )
        if target_date:
            q = q.filter(ExchangeRate.effective_date <= target_date).order_by(ExchangeRate.effective_date.desc())
        else:
            q = q.order_by(ExchangeRate.effective_date.desc())

        rate_record = q.first()
        if rate_record and rate_record.commercial_rate:
            return float(rate_record.commercial_rate)
        return None

    # ========================================================================
    # Invoices Workflow
    # ========================================================================

    def create_invoice(self, payload: LogisticsInvoiceCreate, user_name: str = "System") -> LogisticsServiceInvoice:
        # 1. Validations
        self.validator.validate_shipment(payload.shipment_id, require_active=True)
        partner = self.validator.validate_partner(payload.partner_id)
        self.validator.validate_no_duplicate_invoice(payload.partner_id, payload.invoice_number)
        self.validator.validate_container_locks(payload.bl_number, payload.partner_id, payload.containers)

        code = self.repo.get_next_invoice_code()

        invoice = LogisticsServiceInvoice(
            invoice_code=code,
            shipment_id=payload.shipment_id,
            bl_number=payload.bl_number,
            partner_id=payload.partner_id,
            partner_type=payload.partner_type,
            partner_name=partner.partner_name or payload.partner_name,
            invoice_number=payload.invoice_number.strip(),
            invoice_date=payload.invoice_date,
            currency=payload.currency.upper(),
            total_amount_fx=to_decimal(payload.total_amount_fx),
            exchange_rate=to_decimal(payload.exchange_rate),
            total_amount_egp=to_decimal(payload.total_amount_egp),
            vat_included=payload.vat_included,
            vat_amount=to_decimal(payload.vat_amount),
            wht_deducted=payload.wht_deducted or (to_decimal(payload.wht_amount) > ZERO),
            wht_amount=to_decimal(payload.wht_amount),
            net_payable_egp=to_decimal(payload.net_payable_egp),
            paid_amount_egp=ZERO,
            remaining_amount_egp=to_decimal(payload.net_payable_egp),
            payment_status="UNPAID",
            status="DRAFT",
            approval_status="PENDING",
            insurance_policy_id=payload.insurance_policy_id,
            document_url=payload.document_url,
            notes=payload.notes,
            created_by=user_name,
            updated_by=user_name,
        )

        # Lines
        for line_data in payload.lines:
            line = LogisticsInvoiceLine(
                expense_code=line_data.expense_code,
                line_description=line_data.line_description,
                line_group=line_data.line_group,
                quantity=line_data.quantity,
                unit_price_fx=to_decimal(line_data.unit_price_fx),
                currency=line_data.currency.upper(),
                amount_fx=to_decimal(line_data.amount_fx),
                exchange_rate=to_decimal(line_data.exchange_rate),
                amount_egp=to_decimal(line_data.amount_egp),
                tax_type=line_data.tax_type,
                vat_rate=to_decimal(line_data.vat_rate),
                vat_amount=to_decimal(line_data.vat_amount),
                wht_rate=to_decimal(line_data.wht_rate),
                wht_amount=to_decimal(line_data.wht_amount),
                net_amount_egp=to_decimal(line_data.net_amount_egp),
                is_from_quotation=line_data.is_from_quotation,
            )
            invoice.lines.append(line)

        _reprice_invoice(self.db, invoice, partner, payload)

        # Containers lock
        for cont_data in payload.containers:
            cont = LogisticsInvoiceContainer(
                shipment_id=payload.shipment_id,
                bl_number=payload.bl_number or "",
                container_number=cont_data.container_number.strip().upper(),
                seal_number=cont_data.seal_number,
            )
            invoice.containers.append(cont)

        self.repo.create_invoice(invoice)
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def get_invoice(self, invoice_id: int) -> LogisticsServiceInvoice:
        invoice = self.repo.get_invoice_by_id(invoice_id)
        if not invoice:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Invoice ID {invoice_id} not found.")
        return invoice

    def update_invoice(self, invoice_id: int, payload: LogisticsInvoiceUpdate, user_name: str = "System") -> LogisticsServiceInvoice:
        invoice = self.get_invoice(invoice_id)
        if invoice.status in ["APPROVED", "CANCELLED"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot edit invoice in {invoice.status} status."
            )

        from modules.common.record_version import check_version_precondition, verify_and_bump_version
        check_version_precondition(invoice, payload.version, table_name="logistics_service_invoices")

        if payload.invoice_number and payload.invoice_number != invoice.invoice_number:
            self.validator.validate_no_duplicate_invoice(invoice.partner_id, payload.invoice_number, exclude_id=invoice_id)

        if payload.containers is not None:
            self.validator.validate_container_locks(
                invoice.bl_number, invoice.partner_id, payload.containers, exclude_invoice_id=invoice_id
            )

        verify_and_bump_version(invoice, payload.version, table_name="logistics_service_invoices", db=self.db)

        if payload.invoice_number and payload.invoice_number != invoice.invoice_number:
            invoice.invoice_number = payload.invoice_number.strip()

        if payload.invoice_date:
            invoice.invoice_date = payload.invoice_date
        if payload.currency:
            invoice.currency = payload.currency.upper()
        if payload.total_amount_fx is not None:
            invoice.total_amount_fx = to_decimal(payload.total_amount_fx)
        if payload.exchange_rate is not None:
            invoice.exchange_rate = to_decimal(payload.exchange_rate)
        if payload.total_amount_egp is not None:
            invoice.total_amount_egp = to_decimal(payload.total_amount_egp)
        if payload.vat_included is not None:
            invoice.vat_included = payload.vat_included
        if payload.vat_amount is not None:
            invoice.vat_amount = to_decimal(payload.vat_amount)
        if payload.document_url is not None:
            invoice.document_url = payload.document_url
        if payload.notes is not None:
            invoice.notes = payload.notes

        invoice.updated_by = user_name
        invoice.updated_at = datetime.now(timezone.utc)

        # Update lines if provided
        if payload.lines is not None:
            invoice.lines.clear()
            for line_data in payload.lines:
                line = LogisticsInvoiceLine(
                    expense_code=line_data.expense_code,
                    line_description=line_data.line_description,
                    line_group=line_data.line_group,
                    quantity=line_data.quantity,
                    unit_price_fx=to_decimal(line_data.unit_price_fx),
                    currency=line_data.currency.upper(),
                    amount_fx=to_decimal(line_data.amount_fx),
                    exchange_rate=to_decimal(line_data.exchange_rate),
                    amount_egp=to_decimal(line_data.amount_egp),
                    tax_type=line_data.tax_type,
                    vat_rate=to_decimal(line_data.vat_rate),
                    vat_amount=to_decimal(line_data.vat_amount),
                    wht_rate=to_decimal(line_data.wht_rate),
                    wht_amount=to_decimal(line_data.wht_amount),
                    net_amount_egp=to_decimal(line_data.net_amount_egp),
                    is_from_quotation=line_data.is_from_quotation,
                )
                invoice.lines.append(line)

        if payload.model_fields_set & {
            "vat_included", "vat_amount", "wht_subject", "wht_amount", "wht_deducted", "lines",
            "invoice_date", "total_amount_egp", "net_payable_egp",
        }:
            _reprice_invoice(self.db, invoice, invoice.partner, payload)

        # Update containers if provided
        if payload.containers is not None:
            invoice.containers.clear()
            for cont_data in payload.containers:
                cont = LogisticsInvoiceContainer(
                    shipment_id=invoice.shipment_id,
                    bl_number=invoice.bl_number or "",
                    container_number=cont_data.container_number.strip().upper(),
                    seal_number=cont_data.seal_number,
                )
                invoice.containers.append(cont)

        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def submit_invoice(self, invoice_id: int, user_name: str = "System") -> LogisticsServiceInvoice:
        invoice = self.get_invoice(invoice_id)
        if invoice.status != "DRAFT":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only DRAFT invoices can be submitted.")
        from modules.common.record_version import bump_version_only
        bump_version_only(invoice, table_name="logistics_service_invoices")
        invoice.status = "SUBMITTED"
        invoice.updated_by = user_name
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def approve_invoice(self, invoice_id: int, user_name: str = "System") -> LogisticsServiceInvoice:
        invoice = self.get_invoice(invoice_id)
        if invoice.status not in ["DRAFT", "SUBMITTED"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invoice is already approved or cancelled.")
        from modules.common.record_version import bump_version_only
        bump_version_only(invoice, table_name="logistics_service_invoices")
        invoice.status = "APPROVED"
        invoice.approval_status = "APPROVED"
        invoice.updated_by = user_name
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def cancel_invoice(self, invoice_id: int, user_name: str = "System") -> LogisticsServiceInvoice:
        invoice = self.get_invoice(invoice_id)
        if to_decimal(invoice.paid_amount_egp) > ZERO:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot cancel an invoice with recorded payments or knock-offs."
            )
        from modules.common.record_version import bump_version_only
        bump_version_only(invoice, table_name="logistics_service_invoices")
        invoice.status = "CANCELLED"
        invoice.updated_by = user_name
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def list_invoices(
        self,
        shipment_id: Optional[int] = None,
        partner_id: Optional[int] = None,
        partner_type: Optional[str] = None,
        status: Optional[str] = None,
        payment_status: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[LogisticsServiceInvoice], int]:
        return self.repo.list_invoices(
            shipment_id=shipment_id,
            partner_id=partner_id,
            partner_type=partner_type,
            status=status,
            payment_status=payment_status,
            skip=skip,
            limit=limit,
        )

    # ========================================================================
    # Prefill Lines
    # ========================================================================

    def get_prefill_lines(self, shipment_id: int, partner_type: str, partner_id: int | None = None) -> PrefillLinesResponse:
        shipment = self.validator.validate_shipment(shipment_id)
        cbe_rate = self.get_cbe_exchange_rate("USD")
        lines: List[PrefillLineItem] = []

        from modules.common.system_parameters import get_float_parameter
        std_vat_rate = get_float_parameter(self.db, "VAT_STANDARD_RATE", 14.0)
        partner = self.validator.validate_partner(partner_id) if partner_id is not None else None
        can_withhold = partner is None or (not partner.is_foreign and bool(partner.wht_subject))


        ptype = partner_type.lower()
        if ptype == "freight":
            # 21 Standard Items
            standard_21 = [
                # Group A: Ocean Freight & Carrier charges
                ("EXP-OF-001", "Ocean Freight (نولون بحري)", "ocean_freight", "professional_fee", 1.0),
                ("EXP-OF-002", "Bunker Adjustment Factor - BAF (تعديل أسعار الوقود)", "ocean_freight", "professional_fee", 0.0),
                ("EXP-OF-003", "Currency Adjustment Factor - CAF (تعديل سعر الصرف)", "ocean_freight", "professional_fee", 0.0),
                ("EXP-OF-004", "ISPS / Security Charge (رسوم الأمن والسلامة الدولية)", "ocean_freight", "government_fee", 0.0),
                # Group B: Port of Discharge Local Charges
                ("EXP-PC-001", "Terminal Handling Charges - THC (رسوم مناولة الرصيف)", "port_charges", "professional_fee", 1.0),
                ("EXP-PC-002", "Port Storage Charges (أرضيات الميناء)", "port_charges", "government_fee", 0.0),
                ("EXP-PC-003", "Demurrage / Detention Charges (غرامات تأخير الحاويات)", "port_charges", "professional_fee", 1.0),
                ("EXP-PC-004", "Port Dues & Harbor Fees (رسوم ورسو الميناء)", "port_charges", "government_fee", 0.0),
                ("EXP-PC-005", "Container Seal Fee (رسوم السيل الجمركي)", "port_charges", "government_fee", 0.0),
                ("EXP-PC-006", "Delivery Order - D/O Fee (مصاريف إذن التسليم)", "port_charges", "professional_fee", 1.0),
                ("EXP-PC-007", "Gate In / Gate Out Charges (رسوم بوابات الميناء)", "port_charges", "government_fee", 0.0),
                ("EXP-PC-008", "Manifest Amendment Fee (رسوم تعديل المانيفست)", "port_charges", "professional_fee", 1.0),
                ("EXP-PC-009", "Container Inspection & Cleaning (فحص وغسيل الحاوية)", "port_charges", "professional_fee", 1.0),
                # Group C: Origin & Documentation Fees
                ("EXP-OC-001", "Export Clearance at Origin (تخليص جمركي صادر بالمنشأ)", "origin_charges", "professional_fee", 0.0),
                ("EXP-OC-002", "Origin Documentation Fee (مصاريف وثائق الشحن بالمنشأ)", "origin_charges", "professional_fee", 0.0),
                ("EXP-OC-003", "Telex Release / Surrender Fee (رسوم التلكس ريليس)", "origin_charges", "professional_fee", 1.0),
                ("EXP-OC-004", "Bill of Lading Issuance Fee (رسوم إصدار البوليصة)", "origin_charges", "professional_fee", 1.0),
                ("EXP-OC-005", "Inland Haulage at Origin (نقل داخلي في بلد المنشأ)", "origin_charges", "professional_fee", 0.0),
                ("EXP-OC-006", "Origin Terminal Handling - OTHC (مناولة ميناء الشحن)", "origin_charges", "professional_fee", 0.0),
                ("EXP-OC-007", "Fumigation & Phytosanitary (رسوم التبخير والصحة النباتية)", "origin_charges", "government_fee", 0.0),
                ("EXP-OC-008", "Certificate of Origin Authentication (توثيق شهادة المنشأ)", "origin_charges", "government_fee", 0.0),
            ]
            for code, desc, grp, ttype, wht in standard_21:
                lines.append(
                    PrefillLineItem(
                        expense_code=code,
                        line_description=desc,
                        line_group=grp,
                        quantity=1.0,
                        unit_price_fx=0.0,
                        currency="USD",
                        amount_fx=0.0,
                        exchange_rate=cbe_rate,
                        amount_egp=0.0,
                        tax_type=ttype,
                        vat_rate=std_vat_rate if ttype == "professional_fee" else 0.0,
                        wht_rate=wht if can_withhold else 0.0,
                        is_from_quotation=True,
                    )
                )

        elif ptype == "clearance":
            clearance_standard = [
                ("EXP-CLR-001", "Clearance Professional Fees (أتعاب التخليص الجمركي)", "clearance_fees", "professional_fee", 1.0),
                ("EXP-CLR-002", "Form 46 Processing & Customs Stamp (دمغات واستمارة 46)", "clearance_fees", "government_fee", 0.0),
                ("EXP-CLR-003", "Port & Authority Inspection Charges (رسوم الكشف والتثمين)", "clearance_fees", "government_fee", 0.0),
                ("EXP-CLR-004", "Customs Laboratory & Testing (فحص معامل ومختبرات نافذة)", "clearance_fees", "government_fee", 0.0),
                ("EXP-CLR-005", "Stevedoring & Port Labor (عتالة وتعتيق الميناء)", "clearance_fees", "professional_fee", 1.0),
                ("EXP-CLR-006", "X-Ray Scanning Fees (رسوم جهاز الفحص بالأشعة)", "clearance_fees", "government_fee", 0.0),
                ("EXP-CLR-007", "Truck Demurrage at Customs (أرضيات سيارات الكشف)", "clearance_fees", "professional_fee", 1.0),
                ("EXP-CLR-008", "Customs Gate Pass & Release Permit (تصاريح الخروج والبوابة)", "clearance_fees", "government_fee", 0.0),
                ("EXP-CLR-009", "Miscellaneous & Administrative Receipts (إيصالات ونثريات)", "clearance_fees", "government_fee", 0.0),
            ]
            for code, desc, grp, ttype, wht in clearance_standard:
                lines.append(
                    PrefillLineItem(
                        expense_code=code,
                        line_description=desc,
                        line_group=grp,
                        quantity=1.0,
                        unit_price_fx=0.0,
                        currency="EGP",
                        amount_fx=0.0,
                        exchange_rate=1.0,
                        amount_egp=0.0,
                        tax_type=ttype,
                        vat_rate=std_vat_rate if ttype == "professional_fee" else 0.0,
                        wht_rate=wht if can_withhold else 0.0,
                        is_from_quotation=True,
                    )
                )

        elif ptype == "insurance":
            policy = self.repo.get_policy_by_shipment(shipment_id)
            if policy:
                lines = [
                    PrefillLineItem(
                        expense_code="EXP-INS-001",
                        line_description=f"Marine Cargo Insurance Premium (قسط التأمين البحري) - {policy.policy_number}",
                        line_group="insurance",
                        quantity=1.0,
                        unit_price_fx=policy.premium_amount_fx,
                        currency=policy.insured_value_currency,
                        amount_fx=policy.premium_amount_fx,
                        exchange_rate=policy.exchange_rate,
                        amount_egp=policy.premium_amount_egp,
                        tax_type="insurance_fee",
                        vat_rate=0.0,
                        wht_rate=0.0,
                        net_amount_egp=policy.premium_amount_egp,
                        is_from_quotation=True,
                    ),
                    PrefillLineItem(
                        expense_code="EXP-INS-002",
                        line_description="Proportional Stamp Duty (ضريبة الدمغة النسبية 0.1%)",
                        line_group="insurance",
                        quantity=1.0,
                        unit_price_fx=policy.stamp_duty_egp,
                        currency="EGP",
                        amount_fx=policy.stamp_duty_egp,
                        exchange_rate=1.0,
                        amount_egp=policy.stamp_duty_egp,
                        tax_type="government_fee",
                        vat_rate=0.0,
                        wht_rate=0.0,
                        net_amount_egp=policy.stamp_duty_egp,
                        is_from_quotation=True,
                    ),
                    PrefillLineItem(
                        expense_code="EXP-INS-003",
                        line_description="FRA Supervisory & Inspection Fee (رسوم رقابة مالية 12%)",
                        line_group="insurance",
                        quantity=1.0,
                        unit_price_fx=policy.supervisory_fee_egp,
                        currency="EGP",
                        amount_fx=policy.supervisory_fee_egp,
                        exchange_rate=1.0,
                        amount_egp=policy.supervisory_fee_egp,
                        tax_type="government_fee",
                        vat_rate=0.0,
                        wht_rate=0.0,
                        net_amount_egp=policy.supervisory_fee_egp,
                        is_from_quotation=True,
                    ),
                ]

        return PrefillLinesResponse(
            shipment_id=shipment_id,
            partner_type=partner_type,
            currency="USD" if ptype == "freight" else "EGP",
            exchange_rate=cbe_rate if ptype == "freight" else 1.0,
            lines=lines,
        )

    # ========================================================================
    # Insurance Policies
    # ========================================================================

    def calculate_insurance_preview(
        self,
        shipment_id: int,
        premium_rate: float = 0.35,
        coverage_type: str = "all_risks",
    ) -> InsurancePreviewResponse:
        shipment = self.validator.validate_shipment(shipment_id)
        # CIF base is estimated_cost or 25,000 as fallback
        cif_fx = to_decimal(shipment.estimated_cost or 25000.0)
        currency = shipment.estimated_cost_currency or "USD"
        rate = self.get_cbe_exchange_rate(currency)
        if rate is None:
            from modules.financial_settlement.validators import fx_rate_missing_error
            raise fx_rate_missing_error(currency.upper(), date.today(), item_ref="INSURANCE-PREVIEW")

        rate_dec = to_decimal(rate)
        premium_rate_dec = to_decimal(premium_rate)
        insured_value_fx = cif_fx * Decimal("1.10")  # Standard Egyptian Marine Insurance rule: CIF + 10%
        premium_fx = insured_value_fx * (premium_rate_dec / Decimal("100"))
        premium_egp = premium_fx * rate_dec
        stamp_duty_egp = premium_egp * Decimal("0.001")  # 0.1% stamp duty
        supervisory_fee_egp = premium_egp * Decimal("0.12")  # 12% FRA supervisory fee
        net_premium_egp = premium_egp + stamp_duty_egp + supervisory_fee_egp

        return InsurancePreviewResponse(
            shipment_id=shipment_id,
            cif_value_fx=float(q_money(cif_fx)),
            insured_value_fx=float(q_money(insured_value_fx)),
            currency=currency,
            exchange_rate=float(rate_dec),
            premium_rate=float(premium_rate_dec),
            premium_amount_fx=float(q_money(premium_fx)),
            premium_amount_egp=float(q_money(premium_egp)),
            stamp_duty_egp=float(q_money(stamp_duty_egp)),
            supervisory_fee_egp=float(q_money(supervisory_fee_egp)),
            net_premium_egp=float(q_money(net_premium_egp)),
        )

    def create_insurance_policy(self, payload: InsurancePolicyCreate, user_name: str = "System") -> InsurancePolicy:
        self.validator.validate_shipment(payload.shipment_id, require_active=True)
        self.validator.validate_partner(payload.insurance_company_id, expected_types=["Insurance", "Insurance Company"])

        code = self.repo.get_next_policy_code()

        policy = InsurancePolicy(
            policy_code=code,
            shipment_id=payload.shipment_id,
            bl_number=payload.bl_number,
            insurance_company_id=payload.insurance_company_id,
            insurance_company_name=payload.insurance_company_name,
            policy_number=payload.policy_number.strip(),
            policy_date=payload.policy_date,
            coverage_start=payload.coverage_start,
            coverage_end=payload.coverage_end,
            coverage_type=payload.coverage_type,
            insured_value_fx=to_decimal(payload.insured_value_fx),
            insured_value_currency=payload.insured_value_currency.upper(),
            premium_rate=to_decimal(payload.premium_rate),
            premium_amount_fx=to_decimal(payload.premium_amount_fx),
            exchange_rate=to_decimal(payload.exchange_rate),
            premium_amount_egp=to_decimal(payload.premium_amount_egp),
            stamp_duty_egp=to_decimal(payload.stamp_duty_egp),
            supervisory_fee_egp=to_decimal(payload.supervisory_fee_egp),
            net_premium_egp=to_decimal(payload.net_premium_egp),
            beneficiary=payload.beneficiary,
            status="issued",
            claim_amount_egp=ZERO,
            invoice_generated=False,
            notes=payload.notes,
            created_by=user_name,
            updated_by=user_name,
        )

        self.repo.create_policy(policy)
        self.db.commit()
        self.db.refresh(policy)
        return policy

    def generate_invoice_from_policy(self, policy_id: int, user_name: str = "System") -> LogisticsServiceInvoice:
        policy = self.repo.get_policy_by_id(policy_id)
        if not policy:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Policy ID {policy_id} not found.")

        if policy.invoice_generated:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"An invoice has already been generated for policy {policy.policy_number}."
            )

        invoice_payload = LogisticsInvoiceCreate(
            shipment_id=policy.shipment_id,
            bl_number=policy.bl_number,
            partner_id=policy.insurance_company_id,
            partner_type="insurance",
            partner_name=policy.insurance_company_name,
            invoice_number=f"INV-POL-{policy.policy_number}",
            invoice_date=datetime.now(timezone.utc),
            currency=policy.insured_value_currency,
            total_amount_fx=policy.premium_amount_fx,
            exchange_rate=policy.exchange_rate,
            total_amount_egp=policy.net_premium_egp,
            vat_included=False,
            vat_amount=0.0,
            wht_deducted=False,
            wht_amount=0.0,
            net_payable_egp=policy.net_premium_egp,
            insurance_policy_id=policy.policy_id,
            notes=f"Auto-generated service invoice for Marine Insurance Policy {policy.policy_number}",
            lines=[
                LogisticsInvoiceLineCreate(
                    expense_code="EXP-INS-001",
                    line_description=f"Marine Insurance Premium - {policy.policy_number}",
                    line_group="insurance",
                    quantity=1.0,
                    unit_price_fx=policy.premium_amount_fx,
                    currency=policy.insured_value_currency,
                    amount_fx=policy.premium_amount_fx,
                    exchange_rate=policy.exchange_rate,
                    amount_egp=policy.premium_amount_egp,
                    tax_type="insurance_fee",
                    vat_rate=0.0,
                    wht_rate=0.0,
                    net_amount_egp=policy.premium_amount_egp,
                    is_from_quotation=True,
                ),
                LogisticsInvoiceLineCreate(
                    expense_code="EXP-INS-002",
                    line_description="Proportional Stamp Duty (0.1%)",
                    line_group="insurance",
                    quantity=1.0,
                    unit_price_fx=policy.stamp_duty_egp,
                    currency="EGP",
                    amount_fx=policy.stamp_duty_egp,
                    exchange_rate=1.0,
                    amount_egp=policy.stamp_duty_egp,
                    tax_type="government_fee",
                    vat_rate=0.0,
                    wht_rate=0.0,
                    net_amount_egp=policy.stamp_duty_egp,
                    is_from_quotation=True,
                ),
                LogisticsInvoiceLineCreate(
                    expense_code="EXP-INS-003",
                    line_description="FRA Supervisory & Inspection Fee (12%)",
                    line_group="insurance",
                    quantity=1.0,
                    unit_price_fx=policy.supervisory_fee_egp,
                    currency="EGP",
                    amount_fx=policy.supervisory_fee_egp,
                    exchange_rate=1.0,
                    amount_egp=policy.supervisory_fee_egp,
                    tax_type="government_fee",
                    vat_rate=0.0,
                    wht_rate=0.0,
                    net_amount_egp=policy.supervisory_fee_egp,
                    is_from_quotation=True,
                ),
            ],
        )

        invoice = self.create_invoice(invoice_payload, user_name=user_name)
        from modules.common.record_version import bump_version_only
        bump_version_only(policy, table_name="insurance_policies", db=self.db)
        policy.invoice_generated = True
        policy.updated_by = user_name
        self.db.commit()
        return invoice

    def record_insurance_claim(self, policy_id: int, payload: InsurancePolicyClaimCreate, user_name: str = "System") -> InsurancePolicy:
        policy = self.repo.get_policy_by_id(policy_id)
        if not policy:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Policy ID {policy_id} not found.")

        from modules.common.record_version import verify_and_bump_version_or_409
        verify_and_bump_version_or_409(
            policy, expected_version=payload.version, table_name="insurance_policies", db=self.db
        )
        policy.claim_reference = payload.claim_reference
        policy.claim_amount_egp = to_decimal(payload.claim_amount_egp)
        policy.claim_status = payload.claim_status
        policy.status = "claimed"
        policy.updated_by = user_name
        self.db.commit()
        self.db.refresh(policy)
        return policy

    # ========================================================================
    # Container Locks & 3-Way Match
    # ========================================================================

    def get_container_lock_status(self, shipment_id: int, bl_number: str) -> ContainerLockStatusResponse:
        shipment = self.validator.validate_shipment(shipment_id)
        # Fetch containers from shipment containers_loading_data or booking
        containers_raw = []
        if hasattr(shipment, "containers_loading_data") and shipment.containers_loading_data:
            containers_raw = shipment.containers_loading_data
        elif hasattr(shipment, "packing_lists_data") and shipment.packing_lists_data:
            containers_raw = shipment.packing_lists_data

        items: List[ContainerLockStatusItem] = []
        all_billed = (
            self.db.query(LogisticsInvoiceContainer)
            .join(LogisticsServiceInvoice, LogisticsInvoiceContainer.invoice_id == LogisticsServiceInvoice.invoice_id)
            .filter(
                LogisticsInvoiceContainer.bl_number == bl_number,
                LogisticsServiceInvoice.is_active == True,
                LogisticsServiceInvoice.status != "CANCELLED",
            )
            .all()
        )
        billed_map = {b.container_number.upper(): b for b in all_billed}

        if containers_raw:
            for c in containers_raw:
                c_num = (c.get("container_no") or c.get("container_number") or "").strip().upper()
                if not c_num:
                    continue
                seal = c.get("seal_no") or c.get("seal_number")
                b_info = billed_map.get(c_num)
                items.append(
                    ContainerLockStatusItem(
                        container_number=c_num,
                        seal_number=seal,
                        is_billed=b_info is not None,
                        billed_by_partner_id=b_info.invoice.partner_id if b_info and b_info.invoice else None,
                        billed_by_partner_name=b_info.invoice.partner_name if b_info and b_info.invoice else None,
                        invoice_number=b_info.invoice.invoice_number if b_info and b_info.invoice else None,
                    )
                )
        else:
            # If no raw containers in shipment, populate directly from billed containers
            for b in all_billed:
                items.append(
                    ContainerLockStatusItem(
                        container_number=b.container_number,
                        seal_number=b.seal_number,
                        is_billed=True,
                        billed_by_partner_id=b.invoice.partner_id if b.invoice else None,
                        billed_by_partner_name=b.invoice.partner_name if b.invoice else None,
                        invoice_number=b.invoice.invoice_number if b.invoice else None,
                    )
                )

        return ContainerLockStatusResponse(shipment_id=shipment_id, bl_number=bl_number, containers=items)

    def validate_three_way_match(self, invoice_id: int) -> ThreeWayMatchResponse:
        invoice = self.get_invoice(invoice_id)
        # Compare invoiced amounts against prefill quotation items
        prefill = self.get_prefill_lines(invoice.shipment_id, invoice.partner_type, invoice.partner_id)
        prefill_map = {p.line_description.lower(): p for p in prefill.lines}

        items: List[ThreeWayMatchItem] = []
        total_quoted = ZERO
        total_invoiced = to_decimal(invoice.net_payable_egp)
        all_matched = True

        for line in invoice.lines:
            quoted_match = prefill_map.get(line.line_description.lower())
            q_amt = to_decimal(quoted_match.net_amount_egp) if quoted_match else ZERO
            line_net = to_decimal(line.net_amount_egp)
            total_quoted += q_amt
            variance = line_net - q_amt
            matched = abs(variance) < Decimal("1")  # within 1 EGP
            if not matched:
                all_matched = False
            items.append(
                ThreeWayMatchItem(
                    item_description=line.line_description,
                    quoted_amount_egp=float(q_money(q_amt)),
                    invoiced_amount_egp=float(q_money(line_net)),
                    variance_egp=float(q_money(variance)),
                    is_matched=matched,
                )
            )

        return ThreeWayMatchResponse(
            invoice_id=invoice_id,
            is_fully_matched=all_matched,
            total_quoted_egp=float(q_money(total_quoted)),
            total_invoiced_egp=float(q_money(total_invoiced)),
            total_variance_egp=float(q_money(total_invoiced - total_quoted)),
            items=items,
        )

    # ========================================================================
    # Clearance Advance Payments
    # ========================================================================

    def create_advance(self, payload: ClearanceAdvancePaymentCreate, user_name: str = "System") -> ClearanceAdvancePayment:
        self.validator.validate_shipment(payload.shipment_id)
        partner = self.validator.validate_partner(payload.clearance_partner_id, expected_types=["Customs Broker", "Broker"])

        code = self.repo.get_next_advance_code()

        advance = ClearanceAdvancePayment(
            advance_code=code,
            shipment_id=payload.shipment_id,
            bl_number=payload.bl_number,
            clearance_partner_id=payload.clearance_partner_id,
            clearance_partner_name=partner.partner_name or payload.clearance_partner_name,
            amount=to_decimal(payload.amount),
            currency=payload.currency.upper(),
            exchange_rate=to_decimal(payload.exchange_rate),
            amount_egp=to_decimal(payload.amount_egp),
            payment_date=payload.payment_date,
            cbe_rate_date=payload.cbe_rate_date,
            disbursed_by=user_name,
            settled_amount_egp=ZERO,
            remaining_amount_egp=to_decimal(payload.amount_egp),
            status="disbursed",
            notes=payload.notes,
            created_by=user_name,
        )

        self.repo.create_advance(advance)
        self.db.commit()
        self.db.refresh(advance)
        return advance

    def settle_advance(self, advance_id: int, payload: ClearanceAdvanceSettlementCreate, user_name: str = "System") -> ClearanceAdvanceSettlement:
        advance = self.repo.get_advance_by_id(advance_id)
        if not advance:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Advance payment ID {advance_id} not found.")

        from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
        check_version_conflict(advance, payload.version, table_name="clearance_advance_payments")

        invoice = self.get_invoice(payload.invoice_id)
        if invoice.partner_type != "clearance":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Can only settle advance against clearance invoices.")

        settle_amt = q_money(min(
            to_decimal(payload.settled_amount_egp),
            to_decimal(advance.remaining_amount_egp),
            to_decimal(invoice.remaining_amount_egp),
        ))
        if settle_amt <= ZERO:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No remaining amount to settle.")

        verify_and_bump_version_or_409(advance, payload.version, table_name="clearance_advance_payments", db=self.db)

        settlement = ClearanceAdvanceSettlement(
            advance_id=advance.advance_id,
            invoice_id=invoice.invoice_id,
            settled_amount_egp=settle_amt,
            settlement_date=datetime.now(timezone.utc),
            notes=payload.notes,
        )

        advance.settled_amount_egp = q_money(to_decimal(advance.settled_amount_egp) + settle_amt)
        advance.remaining_amount_egp = q_money(to_decimal(advance.remaining_amount_egp) - settle_amt)
        if advance.remaining_amount_egp <= Decimal("0.01"):
            advance.status = "fully_settled"
        else:
            advance.status = "partially_settled"

        invoice.paid_amount_egp = q_money(to_decimal(invoice.paid_amount_egp) + settle_amt)
        invoice.remaining_amount_egp = q_money(to_decimal(invoice.remaining_amount_egp) - settle_amt)
        from modules.common.record_version import bump_version_only
        bump_version_only(invoice, table_name="logistics_service_invoices")
        if invoice.remaining_amount_egp <= Decimal("0.01"):
            invoice.payment_status = "FULLY_PAID"
            invoice.remaining_amount_egp = Decimal("0.00")
        else:
            invoice.payment_status = "PARTIALLY_PAID"

        self.repo.create_advance_settlement(settlement)
        self.db.commit()
        self.db.refresh(settlement)
        return settlement

    # ========================================================================
    # Payment Vouchers & Knock-off
    # ========================================================================

    def create_payment_voucher(self, payload: LogisticsPaymentVoucherCreate, user_name: str = "System") -> LogisticsPaymentVoucher:
        partner = self.validator.validate_partner(payload.partner_id)
        self.validator.validate_knockoff_constraints(payload.amount_egp, payload.knockoffs)

        code = self.repo.get_next_voucher_code()
        amount_egp_dec = q_money(to_decimal(payload.amount_egp))
        quantized_knockoffs = [
            (k, q_money(to_decimal(k.knocked_amount_egp))) for k in payload.knockoffs
        ]
        allocated = sum((amt for _, amt in quantized_knockoffs), ZERO)

        voucher = LogisticsPaymentVoucher(
            voucher_code=code,
            shipment_id=payload.shipment_id,
            partner_id=payload.partner_id,
            partner_name=partner.partner_name or payload.partner_name,
            payment_date=payload.payment_date,
            amount=to_decimal(payload.amount),
            currency=payload.currency.upper(),
            exchange_rate=to_decimal(payload.exchange_rate),
            amount_egp=amount_egp_dec,
            cbe_rate_date=payload.cbe_rate_date,
            payment_method=payload.payment_method,
            bank_reference=payload.bank_reference,
            allocated_amount_egp=q_money(allocated),
            unallocated_amount_egp=q_money(amount_egp_dec - allocated),
            status="CONFIRMED",
            notes=payload.notes,
            created_by=user_name,
        )

        for k, knocked_dec in quantized_knockoffs:
            knockoff = InvoiceKnockoff(
                invoice_id=k.invoice_id,
                knocked_amount_egp=knocked_dec,
                knock_date=payload.payment_date,
                notes=k.notes,
            )
            voucher.knockoffs.append(knockoff)

            # Update invoice paid and remaining amount
            invoice = self.repo.get_invoice_by_id(k.invoice_id)
            if invoice:
                invoice.paid_amount_egp = q_money(to_decimal(invoice.paid_amount_egp) + knocked_dec)
                invoice.remaining_amount_egp = q_money(to_decimal(invoice.remaining_amount_egp) - knocked_dec)
                from modules.common.record_version import bump_version_only
                bump_version_only(invoice, table_name="logistics_service_invoices")
                if invoice.remaining_amount_egp <= Decimal("0.01"):
                    invoice.payment_status = "FULLY_PAID"
                    invoice.remaining_amount_egp = Decimal("0.00")
                else:
                    invoice.payment_status = "PARTIALLY_PAID"

        self.repo.create_voucher(voucher)
        self.db.commit()
        self.db.refresh(voucher)
        return voucher

    # ========================================================================
    # Partner Balance Card & Aging
    # ========================================================================

    def get_partner_balance_card(self, partner_id: int) -> PartnerBalanceCardResponse:
        partner = self.validator.validate_partner(partner_id)
        invoices = self.repo.get_partner_invoices_for_aging(partner_id)

        now = datetime.now(timezone.utc)
        total_invoiced = ZERO
        total_paid = ZERO
        balance_due = ZERO
        open_count = 0

        b30 = ZERO
        b60 = ZERO
        b90 = ZERO
        b90p = ZERO

        for inv in invoices:
            total_invoiced += to_decimal(inv.net_payable_egp)
            total_paid += to_decimal(inv.paid_amount_egp)
            rem = to_decimal(inv.remaining_amount_egp)
            if rem > Decimal("0.01"):
                balance_due += rem
                open_count += 1
                age_days = (now - inv.invoice_date.replace(tzinfo=timezone.utc if inv.invoice_date.tzinfo is None else None)).days
                if age_days <= 30:
                    b30 += rem
                elif age_days <= 60:
                    b60 += rem
                elif age_days <= 90:
                    b90 += rem
                else:
                    b90p += rem

        return PartnerBalanceCardResponse(
            partner_id=partner_id,
            partner_name=partner.partner_name,
            partner_type=partner.partner_type,
            total_invoiced_egp=float(q_money(total_invoiced)),
            total_paid_egp=float(q_money(total_paid)),
            balance_due_egp=float(q_money(balance_due)),
            open_invoices_count=open_count,
            aging=AgingBucket(
                current_30_days=float(q_money(b30)),
                days_31_to_60=float(q_money(b60)),
                days_61_to_90=float(q_money(b90)),
                days_90_plus=float(q_money(b90p)),
            ),
        )

    # ========================================================================
    # Partner Ledger (Double-Entry Style Statement)
    # ========================================================================

    def get_partner_ledger(
        self,
        partner_id: int,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> PartnerLedgerResponse:
        partner = self.validator.validate_partner(partner_id)
        invoices = self.repo.get_invoices_for_ledger(partner_id, from_date, to_date)
        vouchers = self.repo.get_vouchers_for_ledger(partner_id, from_date, to_date)

        raw_events: List[Dict[str, Any]] = []

        for inv in invoices:
            raw_events.append({
                "date": inv.invoice_date,
                "type": "INVOICE",
                "ref": inv.invoice_number or inv.invoice_code,
                "desc": f"Invoice: {inv.partner_type.upper()} ({inv.invoice_code}) - {inv.notes or ''}",
                "debit": to_decimal(inv.net_payable_egp),  # Increase liability (due to partner)
                "credit": ZERO,
            })

        for v in vouchers:
            raw_events.append({
                "date": v.payment_date,
                "type": "PAYMENT",
                "ref": v.voucher_code,
                "desc": f"Payment Voucher: {v.payment_method} ({v.voucher_code}) - Ref: {v.bank_reference or 'N/A'}",
                "debit": ZERO,
                "credit": to_decimal(v.amount_egp),  # Decrease liability (paid to partner)
            })

        # Sort chronologically
        raw_events.sort(key=lambda x: x["date"])

        running_balance = ZERO
        total_invoiced = ZERO
        total_paid = ZERO
        entries: List[PartnerLedgerEntrySchema] = []

        for ev in raw_events:
            total_invoiced += ev["debit"]
            total_paid += ev["credit"]
            running_balance += (ev["debit"] - ev["credit"])

            entries.append(PartnerLedgerEntrySchema(
                entry_date=ev["date"],
                entry_type=ev["type"],
                reference_no=ev["ref"],
                description=ev["desc"],
                debit_egp=float(q_money(ev["debit"])),
                credit_egp=float(q_money(ev["credit"])),
                running_balance_egp=float(q_money(running_balance)),
            ))

        return PartnerLedgerResponse(
            partner_id=partner_id,
            partner_name=partner.partner_name,
            partner_type=partner.partner_type,
            from_date=from_date,
            to_date=to_date,
            total_invoiced_egp=float(q_money(total_invoiced)),
            total_paid_egp=float(q_money(total_paid)),
            closing_balance_egp=float(q_money(running_balance)),
            entries=entries,
        )

    # ========================================================================
    # Monthly WHT Form 41 Report
    # ========================================================================

    def get_wht_form41_report(
        self,
        year: int,
        month: Optional[int] = None,
    ) -> WhtForm41ReportResponse:
        invoices = self.repo.get_invoices_for_wht_report(year, month)

        total_gross = ZERO
        total_wht = ZERO
        records: List[WhtForm41RecordSchema] = []

        for inv in invoices:
            from modules.common.errors import CodedHTTPException
            from modules.common.withholding_tax import taxable_base

            if inv.wht_subject is False or (inv.partner is not None and inv.partner.is_foreign):
                continue
            if inv.partner is None and inv.wht_subject is None:
                continue
            try:
                if inv.lines:
                    inv_gross = sum((
                        taxable_base(line.amount_egp, inv.vat_included, line.vat_amount)
                        for line in inv.lines if line.wht_rate and line.tax_type != "government_fee"
                    ), ZERO)
                else:
                    inv_gross = taxable_base(inv.total_amount_egp, inv.vat_included, inv.vat_amount)
            except CodedHTTPException as exc:
                if isinstance(exc.detail, dict) and exc.detail.get("code") in ("WHT_VAT_REQUIRED", "WHT_VAT_INVALID"):
                    import logging
                    logging.getLogger(__name__).warning(
                        "Skipping legacy invoice %s from Form 41 report due to %s",
                        inv.invoice_code,
                        exc.detail.get("code"),
                    )
                    continue
                raise
            inv_wht = to_decimal(inv.wht_amount)
            inv_net = to_decimal(inv.net_payable_egp)
            total_gross += inv_gross
            total_wht += inv_wht

            # determine service type
            st_map = {
                "freight": "نولون وشحن بحري / دولي",
                "clearance": "خدمات تخليص جمركي واستشارات",
                "inspection": "فحص وتفتيش ومعاينة",
                "insurance": "تأمين ونقل بضائع",
            }
            service_ar = st_map.get(inv.partner_type, "خدمات لوجستية وتوريدات")

            # calculate overall wht rate
            wht_pct = (
                float(q_money(inv_wht / inv_gross * Decimal("100")))
                if inv_gross > ZERO
                else 0.0
            )

            records.append(WhtForm41RecordSchema(
                invoice_id=inv.invoice_id,
                invoice_code=inv.invoice_code,
                invoice_number=inv.invoice_number,
                invoice_date=inv.invoice_date,
                partner_name=inv.partner_name,
                partner_type=inv.partner_type,
                service_type=service_ar,
                total_amount_egp=float(q_money(inv_gross)),
                wht_rate=wht_pct,
                wht_amount_egp=float(q_money(inv_wht)),
                net_payable_egp=float(q_money(inv_net)),
            ))

        return WhtForm41ReportResponse(
            year=year,
            month=month,
            total_gross_amount_egp=float(q_money(total_gross)),
            total_wht_amount_egp=float(q_money(total_wht)),
            records_count=len(records),
            records=records,
        )

    # ========================================================================
    # Marine Insurance Claims Workflow
    # ========================================================================

    def update_claim_status(
        self,
        policy_id: int,
        payload: InsurancePolicyClaimStatusUpdate,
        user_name: str = "System",
    ) -> InsurancePolicy:
        policy = self.repo.get_policy_by_id(policy_id)
        if not policy:
            raise HTTPException(status_code=404, detail=f"Policy ID {policy_id} not found.")

        valid_transitions = ["filed", "under_inspection", "accepted", "reimbursed", "rejected"]
        if payload.claim_status not in valid_transitions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid claim status: {payload.claim_status}. Valid: {valid_transitions}",
            )

        from modules.common.record_version import verify_and_bump_version_or_409
        verify_and_bump_version_or_409(
            policy, expected_version=payload.version, table_name="insurance_policies", db=self.db
        )

        policy.claim_status = payload.claim_status
        if payload.claim_amount_egp is not None:
            policy.claim_amount_egp = to_decimal(payload.claim_amount_egp)

        if payload.claim_status == "reimbursed":
            policy.status = "claimed"
        elif payload.claim_status == "rejected":
            policy.status = "issued"

        if payload.notes:
            existing = policy.notes or ""
            policy.notes = f"{existing} | Claim Update ({payload.claim_status}): {payload.notes}".strip(" | ")

        self.db.commit()
        self.db.refresh(policy)
        return policy

