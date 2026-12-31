from datetime import datetime, timezone
from typing import List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.decimal_money import ZERO, q_money, to_decimal
from modules.common.record_version import (
    bump_version_only,
    check_version_conflict,
    verify_and_bump_version_or_409,
)

from modules.broker_custody.model import (
    BrokerCustodyAdvance,
    BrokerExpenseItem,
    BrokerSettlementReceipt,
    CustomsBrokerAdvance,
)
from modules.broker_custody.repository import BrokerCustodyRepository
from modules.broker_custody.schemas import (
    BrokerCustodyAdvanceCreate,
    BrokerCustodyAdvanceUpdate,
    BrokerExpenseItemCreate,
    BrokerExpenseItemUpdate,
    BrokerSettlementReceiptCreate,
    BrokerSettlementReceiptUpdate,
    CustomsBrokerAdvanceCreate,
    CustomsBrokerAdvanceUpdate,
    CustomsSettlementVarianceResponse,
    ExpenseItemApprovalRequest,
    SettlementReconciliationResponse,
)
from modules.broker_custody.validators import (
    validate_approval_status,
    validate_broker_advance_create,
    validate_broker_advance_update,
    validate_broker_expense_create,
    validate_broker_expense_update,
    validate_customs_advance_create,
    validate_customs_advance_update,
    validate_settlement_receipt_create,
    validate_settlement_receipt_update,
)
from modules.common.validators import not_found
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile


def _broker_tax(master, data, row=None):
    """Broker rates are fractions. Resolve from the persisted advance, never client identity."""
    from modules.common.withholding_tax import amounts, resolve_subject

    def field(key):
        value = getattr(data, key)
        return getattr(row, key) if row is not None and value is None else value

    rate = to_decimal(field("tax_withholding_rate"))
    explicit_rate = "tax_withholding_rate" in data.model_fields_set
    explicit_subject = "wht_subject" in data.model_fields_set
    if (
        row is not None
        and master is not None
        and master.is_foreign
        and (to_decimal(getattr(row, "tax_withholding_rate", 0)) > 0 or to_decimal(getattr(row, "tax_withheld_amount", 0)) > 0)
        and not (
            (explicit_rate and rate == 0)
            or (explicit_subject and data.wht_subject is False)
        )
    ):
        from modules.common.withholding_tax import foreign_error
        raise foreign_error()
    claimed = explicit_rate and rate > 0
    subject = resolve_subject(master, field("wht_subject"), claimed=claimed)
    category = field("receipt_type" if hasattr(data, "receipt_type") else "expense_category")
    if (category or "").strip().upper() in {
        "OFFICIAL_DUTIES_TAXES", "WHITE_RECEIPT_CUSTOMS_DUTIES", "PORT_AUTHORITY_RECEIPT",
        "PORT_AUTHORITY_FEES", "OTHER_OFFICIAL_RECEIPT", "RED_RECEIPT_EXAMINATION_INSPECTION",
    }:
        subject = False
    vat = to_decimal(field("vat_amount"))
    included = bool(field("vat_included"))
    tax = amounts(field("amount"), included, vat, subject, rate * 100)
    return {
        "wht_subject": subject, "vat_amount": vat, "vat_included": included,
        "tax_withholding_rate": rate if subject else to_decimal(0), "tax_withheld_amount": tax.withheld,
        "net_amount" if hasattr(data, "receipt_type") else "net_settled_amount": tax.net,
    }


class BrokerCustodyService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BrokerCustodyRepository(db)

    # =======================================================================
    # Wave 1 Customs Broker Advances & Receipts Operations
    # =======================================================================
    def create_customs_advance(
        self, data: CustomsBrokerAdvanceCreate, current_user: str = "system"
    ) -> CustomsBrokerAdvance:
        validate_customs_advance_create(data)

        # 1. Verify Import File
        file = self.db.query(ImportFile).filter(ImportFile.import_file_id == data.import_file_id).first()
        if not file:
            raise not_found("ملف الشحنة", data.import_file_id)

        # 2. Verify Broker
        broker_name = data.broker_name
        if not broker_name:
            provider = (
                self.db.query(ExternalServiceProvider)
                .filter(ExternalServiceProvider.provider_id == data.broker_id)
                .first()
            )
            if not provider:
                raise not_found("المخلص الجمركي", data.broker_id)
            broker_name = provider.partner_name

        code = self.repo.generate_next_customs_advance_code()

        adv = CustomsBrokerAdvance(
            advance_code=code,
            import_file_id=data.import_file_id,
            broker_id=data.broker_id,
            broker_name=broker_name.strip(),
            advance_amount=to_decimal(data.advance_amount),
            disbursement_date=data.disbursement_date,
            payment_method=data.payment_method.strip().upper(),
            status="OPEN",
            settled_amount=ZERO,
            remaining_balance=to_decimal(data.advance_amount),
            notes=data.notes.strip() if data.notes else None,
            created_by=current_user,
            updated_by=current_user,
        )

        self.repo.add_customs_advance(adv)
        self.db.commit()
        self.db.refresh(adv)
        return adv

    def get_customs_advance(self, adv_id: int) -> CustomsBrokerAdvance:
        adv = self.repo.get_customs_advance_by_id(adv_id)
        if not adv:
            raise not_found("عهدة المخلص الجمركي", adv_id)
        return adv

    def list_customs_advances(
        self,
        skip: int = 0,
        limit: int = 50,
        import_file_id: Optional[int] = None,
        broker_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[CustomsBrokerAdvance], int]:
        return self.repo.list_customs_advances(
            skip=skip,
            limit=limit,
            import_file_id=import_file_id,
            broker_id=broker_id,
            status=status,
            search=search,
        )

    def update_customs_advance(
        self, adv_id: int, data: CustomsBrokerAdvanceUpdate, current_user: str = "system"
    ) -> CustomsBrokerAdvance:
        adv = self.get_customs_advance(adv_id)
        check_version_conflict(adv, expected_version=data.version, table_name="customs_broker_advances")
        updates = validate_customs_advance_update(data)
        updates.pop("version", None)

        verify_and_bump_version_or_409(
            adv, expected_version=data.version, table_name="customs_broker_advances", db=self.db
        )

        for key, value in updates.items():
            if key == "advance_amount" and value is not None:
                value = to_decimal(value)
            setattr(adv, key, value)

        if "advance_amount" in updates:
            adv.remaining_balance = q_money(to_decimal(adv.advance_amount) - to_decimal(adv.settled_amount))

        adv.updated_by = current_user
        adv.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(adv)
        return adv

    def delete_customs_advance(
        self, adv_id: int, current_user: str = "system", expected_version: Optional[int] = None
    ) -> None:
        adv = self.get_customs_advance(adv_id)
        verify_and_bump_version_or_409(
            adv, expected_version=expected_version, table_name="customs_broker_advances", db=self.db
        )
        self.repo.soft_delete_customs_advance(adv, current_user=current_user)
        self.db.commit()

    def add_settlement_receipt(
        self, adv_id: int, data: BrokerSettlementReceiptCreate, current_user: str = "system"
    ) -> BrokerSettlementReceipt:
        adv = self.get_customs_advance(adv_id)
        validate_settlement_receipt_create(data)

        amount_d = to_decimal(data.amount)
        tax_fields = _broker_tax(adv.broker, data)

        receipt = BrokerSettlementReceipt(
            advance_id=adv.id,
            receipt_type=data.receipt_type.strip().upper(),
            receipt_number=data.receipt_number.strip(),
            receipt_date=data.receipt_date,
            issuing_entity=data.issuing_entity.strip(),
            amount=amount_d,
            **tax_fields,
            e_invoice_uuid=data.e_invoice_uuid.strip() if data.e_invoice_uuid else None,
            is_official_receipt=data.is_official_receipt,
            verification_status="PENDING",
            notes=data.notes.strip() if data.notes else None,
            created_by=current_user,
            updated_by=current_user,
        )

        self.repo.add_receipt(receipt)
        self.db.commit()
        self.db.refresh(receipt)

        self._recalculate_customs_advance_balance(adv)
        return receipt

    def update_settlement_receipt(
        self, receipt_id: int, data: BrokerSettlementReceiptUpdate, current_user: str = "system"
    ) -> BrokerSettlementReceipt:
        receipt = self.repo.get_receipt_by_id(receipt_id)
        if not receipt:
            raise not_found("إيصال تسوية العهدة", receipt_id)

        check_version_conflict(receipt, expected_version=data.version, table_name="broker_settlement_receipts")

        updates = validate_settlement_receipt_update(data)
        updates.pop("version", None)
        if updates.keys() & {"amount", "tax_withholding_rate", "wht_subject", "vat_included", "vat_amount", "receipt_type", "expense_category"}:
            master = self.get_customs_advance(receipt.advance_id).broker
            updates.update(_broker_tax(master, data, receipt))
        verify_and_bump_version_or_409(
            receipt, expected_version=data.version, table_name="broker_settlement_receipts", db=self.db
        )
        for key, value in updates.items():
            if key == "amount" and value is not None:
                value = to_decimal(value)
            setattr(receipt, key, value)

        receipt.updated_by = current_user
        receipt.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(receipt)

        adv = self.get_customs_advance(receipt.advance_id)
        self._recalculate_customs_advance_balance(adv)
        return receipt

    def delete_settlement_receipt(
        self, receipt_id: int, current_user: str = "system", expected_version: Optional[int] = None
    ) -> None:
        receipt = self.repo.get_receipt_by_id(receipt_id)
        if not receipt:
            raise not_found("إيصال التسوية", receipt_id)

        verify_and_bump_version_or_409(
            receipt, expected_version=expected_version, table_name="broker_settlement_receipts", db=self.db
        )
        adv_id = receipt.advance_id
        self.repo.soft_delete_receipt(receipt, current_user=current_user)
        self.db.commit()

        adv = self.get_customs_advance(adv_id)
        self._recalculate_customs_advance_balance(adv)

    def reconcile_customs_settlement(self, adv_id: int) -> CustomsSettlementVarianceResponse:
        adv = self.get_customs_advance(adv_id)
        receipts = self.repo.list_receipts(adv.id)

        adv_amt = to_decimal(adv.advance_amount)
        total_gross = sum((to_decimal(r.amount) for r in receipts), ZERO)
        total_tax_withheld = sum((to_decimal(r.tax_withheld_amount) for r in receipts), ZERO)
        total_net = sum((to_decimal(r.net_amount) for r in receipts), ZERO)
        variance = q_money(adv_amt - total_net)

        white_total = sum((to_decimal(r.net_amount) for r in receipts if "WHITE" in r.receipt_type), ZERO)
        red_total = sum((to_decimal(r.net_amount) for r in receipts if "RED" in r.receipt_type), ZERO)
        port_total = sum((to_decimal(r.net_amount) for r in receipts if "PORT" in r.receipt_type), ZERO)
        broker_total = sum((to_decimal(r.net_amount) for r in receipts if "BROKER" in r.receipt_type), ZERO)
        other_total = sum((to_decimal(r.net_amount) for r in receipts if r.receipt_type not in {
            "WHITE_RECEIPT_CUSTOMS_DUTIES", "RED_RECEIPT_EXAMINATION_INSPECTION", "PORT_AUTHORITY_RECEIPT", "BROKER_SERVICE_FEE"
        }), ZERO)

        verified_cnt = sum(1 for r in receipts if r.verification_status == "VERIFIED")
        pending_cnt = sum(1 for r in receipts if r.verification_status == "PENDING")

        return CustomsSettlementVarianceResponse(
            advance_id=adv.id,
            advance_code=adv.advance_code,
            advance_amount=float(q_money(adv_amt)),
            total_receipts_amount=float(q_money(total_gross)),
            total_tax_withheld=float(q_money(total_tax_withheld)),
            total_net_settled=float(q_money(total_net)),
            variance_amount=float(variance),
            status=adv.status,
            white_receipts_total=float(q_money(white_total)),
            red_receipts_total=float(q_money(red_total)),
            port_receipts_total=float(q_money(port_total)),
            broker_fees_total=float(q_money(broker_total)),
            other_receipts_total=float(q_money(other_total)),
            verified_receipts_count=verified_cnt,
            pending_receipts_count=pending_cnt,
        )

    def _recalculate_customs_advance_balance(self, adv: CustomsBrokerAdvance) -> None:
        receipts = self.repo.list_receipts(adv.id)
        total_net = sum((to_decimal(r.net_amount) for r in receipts), ZERO)

        adv.settled_amount = q_money(total_net)
        adv.remaining_balance = q_money(to_decimal(adv.advance_amount) - adv.settled_amount)

        if adv.settled_amount == ZERO:
            adv.status = "OPEN"
        elif adv.remaining_balance <= ZERO:
            adv.status = "SETTLED"
        else:
            adv.status = "PARTIALLY_SETTLED"

        adv.updated_at = datetime.now(timezone.utc)
        bump_version_only(adv, table_name="customs_broker_advances", db=self.db)
        self.db.commit()
        self.db.refresh(adv)

    # =======================================================================
    # Legacy Operations (Preserved)
    # =======================================================================
    def create_advance(
        self, data: BrokerCustodyAdvanceCreate, current_user: str = "system"
    ) -> BrokerCustodyAdvance:
        validate_broker_advance_create(data)

        imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == data.import_file_id).first()
        if not imp_file:
            raise not_found("ملف الشحنة", data.import_file_id)

        broker_name = data.broker_name
        if not broker_name:
            provider = (
                self.db.query(ExternalServiceProvider)
                .filter(ExternalServiceProvider.provider_id == data.broker_id)
                .first()
            )
            if not provider:
                raise not_found("المخلص الجمركي", data.broker_id)
            broker_name = provider.partner_name

        advance_code = self.repo.generate_next_advance_code()

        advance = BrokerCustodyAdvance(
            advance_code=advance_code,
            import_file_id=data.import_file_id,
            import_file_code=imp_file.import_file_code,
            broker_id=data.broker_id,
            broker_name=broker_name.strip(),
            advance_amount=to_decimal(data.advance_amount),
            disbursement_date=data.disbursement_date,
            payment_method=data.payment_method.strip().upper(),
            status="OPEN",
            settled_amount=ZERO,
            remaining_balance=to_decimal(data.advance_amount),
            notes=data.notes,
            created_by=current_user,
            updated_by=current_user,
        )

        self.repo.add_advance(advance)
        self.db.commit()
        self.db.refresh(advance)
        return advance

    def get_advance(self, advance_id: int) -> BrokerCustodyAdvance:
        advance = self.repo.get_advance_by_id(advance_id)
        if not advance:
            raise not_found("عهدة المخلص الجمركي", advance_id)
        return advance

    def list_advances(
        self,
        skip: int = 0,
        limit: int = 50,
        import_file_id: Optional[int] = None,
        broker_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[BrokerCustodyAdvance], int]:
        return self.repo.list_advances(
            skip=skip,
            limit=limit,
            import_file_id=import_file_id,
            broker_id=broker_id,
            status=status,
            search=search,
        )

    def update_advance(
        self, advance_id: int, data: BrokerCustodyAdvanceUpdate, current_user: str = "system"
    ) -> BrokerCustodyAdvance:
        advance = self.get_advance(advance_id)
        check_version_conflict(advance, expected_version=data.version, table_name="broker_custody_advances")
        updates = validate_broker_advance_update(data)
        updates.pop("version", None)

        verify_and_bump_version_or_409(
            advance, expected_version=data.version, table_name="broker_custody_advances", db=self.db
        )

        for key, value in updates.items():
            if key == "advance_amount" and value is not None:
                value = to_decimal(value)
            setattr(advance, key, value)

        if "advance_amount" in updates:
            advance.remaining_balance = q_money(to_decimal(advance.advance_amount) - to_decimal(advance.settled_amount))

        advance.updated_by = current_user
        advance.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(advance)
        return advance

    def delete_advance(
        self, advance_id: int, current_user: str = "system", expected_version: Optional[int] = None
    ) -> None:
        advance = self.get_advance(advance_id)
        verify_and_bump_version_or_409(
            advance, expected_version=expected_version, table_name="broker_custody_advances", db=self.db
        )
        advance.updated_by = current_user
        self.repo.soft_delete_advance(advance)
        self.db.commit()

    def add_expense_item(
        self, advance_id: int, data: BrokerExpenseItemCreate, current_user: str = "system"
    ) -> BrokerExpenseItem:
        advance = self.get_advance(advance_id)
        validate_broker_expense_create(data)

        amount_d = to_decimal(data.amount)
        tax_fields = _broker_tax(advance.broker, data)

        item = BrokerExpenseItem(
            advance_id=advance.advance_id,
            expense_category=data.expense_category.strip().upper(),
            is_e_invoice_backed=data.is_e_invoice_backed,
            e_invoice_uuid=data.e_invoice_uuid.strip() if data.e_invoice_uuid else None,
            receipt_reference=data.receipt_reference.strip() if data.receipt_reference else None,
            amount=amount_d,
            **tax_fields,
            approval_status=data.approval_status.strip().upper(),
            verified_by=None,
            notes=data.notes,
            created_by=current_user,
            updated_by=current_user,
        )

        self.repo.add_expense_item(item)
        self.db.commit()
        self.db.refresh(item)

        self._recalculate_advance_balance(advance)
        return item

    def update_expense_item(
        self, item_id: int, data: BrokerExpenseItemUpdate, current_user: str = "system"
    ) -> BrokerExpenseItem:
        item = self.repo.get_expense_item_by_id(item_id)
        if not item:
            raise not_found("بند مصروف العهدة", item_id)

        updates = validate_broker_expense_update(data)
        if updates.keys() & {"amount", "tax_withholding_rate", "wht_subject", "vat_included", "vat_amount", "receipt_type", "expense_category"}:
            master = self.get_advance(item.advance_id).broker
            updates.update(_broker_tax(master, data, item))
        for key, value in updates.items():
            if key == "amount" and value is not None:
                value = to_decimal(value)
            setattr(item, key, value)

        item.updated_by = current_user
        item.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(item)

        advance = self.get_advance(item.advance_id)
        self._recalculate_advance_balance(advance)
        return item

    def approve_expense_item(
        self, item_id: int, payload: ExpenseItemApprovalRequest, current_user: str = "system"
    ) -> BrokerExpenseItem:
        item = self.repo.get_expense_item_by_id(item_id)
        if not item:
            raise not_found("بند مصروف العهدة", item_id)

        validate_approval_status(payload.approval_status)
        item.approval_status = payload.approval_status.strip().upper()
        item.verified_by = payload.verified_by or current_user
        if payload.notes:
            item.notes = payload.notes
        item.updated_by = current_user
        item.updated_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(item)

        advance = self.get_advance(item.advance_id)
        self._recalculate_advance_balance(advance)
        return item

    def delete_expense_item(self, item_id: int, current_user: str = "system") -> None:
        item = self.repo.get_expense_item_by_id(item_id)
        if not item:
            raise not_found("بند المصروف", item_id)

        advance_id = item.advance_id
        item.updated_by = current_user
        self.repo.soft_delete_expense_item(item)
        self.db.commit()

        advance = self.get_advance(advance_id)
        self._recalculate_advance_balance(advance)

    def reconcile_settlement(self, advance_id: int) -> SettlementReconciliationResponse:
        advance = self.get_advance(advance_id)
        items = self.repo.list_expense_items(advance.advance_id)

        approved_items = [i for i in items if i.approval_status == "APPROVED"]
        adv_amt = to_decimal(advance.advance_amount)
        rem_bal = to_decimal(advance.remaining_balance)
        total_claimed = sum((to_decimal(i.amount) for i in approved_items), ZERO)
        total_wht = sum((to_decimal(i.tax_withheld_amount) for i in approved_items), ZERO)
        total_net = sum((to_decimal(i.net_settled_amount) for i in approved_items), ZERO)

        approved_count = len(approved_items)
        pending_count = sum(1 for i in items if i.approval_status == "PENDING")

        return SettlementReconciliationResponse(
            advance_id=advance.advance_id,
            advance_code=advance.advance_code,
            advance_amount=float(q_money(adv_amt)),
            total_expenses_claimed=float(q_money(total_claimed)),
            total_tax_withheld_w41=float(q_money(total_wht)),
            total_net_settled=float(q_money(total_net)),
            balance_remaining=float(q_money(rem_bal)),
            status=advance.status,
            approved_items_count=approved_count,
            pending_items_count=pending_count,
            reconciliation_summary=f"العهدة: {q_money(adv_amt):,.2f} ج.م | المسدد: {q_money(total_net):,.2f} ج.م | المتبقي: {q_money(rem_bal):,.2f} ج.م",
        )

    def approve_petty_cash(
        self, item_id: int, payload: ExpenseItemApprovalRequest, current_user: str = "system"
    ) -> BrokerExpenseItem:
        return self.approve_expense_item(item_id, payload, current_user=current_user)

    def reconcile_and_settle(
        self, advance_id: int, current_user: str = "system"
    ) -> SettlementReconciliationResponse:
        return self.reconcile_settlement(advance_id)

    def _recalculate_advance_balance(self, advance: BrokerCustodyAdvance) -> None:
        items = self.repo.list_expense_items(advance.advance_id)
        total_settled = sum((to_decimal(i.net_settled_amount) for i in items if i.approval_status == "APPROVED"), ZERO)

        advance.settled_amount = q_money(total_settled)
        advance.remaining_balance = q_money(to_decimal(advance.advance_amount) - advance.settled_amount)

        if advance.settled_amount == ZERO:
            advance.status = "OPEN"
        elif advance.remaining_balance <= ZERO:
            advance.status = "SETTLED"
        else:
            advance.status = "PARTIALLY_SETTLED"

        advance.updated_at = datetime.now(timezone.utc)
        bump_version_only(advance, table_name="broker_custody_advances", db=self.db)
        self.db.commit()
        self.db.refresh(advance)
