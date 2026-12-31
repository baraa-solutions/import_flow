"""
Customs Consultation & Broker Price Lists Service Engine (BP-009)
"""

import copy
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.common import enum_codes
from modules.common.errors import CodedHTTPException, best_effort
from modules.common.record_version import bump_version_only, verify_and_bump_version_or_409
from modules.common.system_messages import to_item
from modules.common.validators import get_or_404, require_active
from modules.purchase_orders.display import display_description
from modules.import_files.model import ImportFile
from modules.customs_consultation.model import (
    BrokerPriceList,
    BrokerPriceListItem,
    ClearanceExpenseType,
    CustomsBrokerQuoteItem,
    CustomsChecklistItem,
    CustomsConsultationSession,
)
from modules.customs_consultation.repository import (
    BrokerPriceListRepository,
    ClearanceExpenseTypeRepository,
    CustomsConsultationRepository,
)
from modules.customs_consultation.schemas import (
    BrokerPriceListCreate,
    BrokerPriceListResponse,
    BrokerPriceListUpdate,
    ClearanceExpenseTypeCreate,
    ClearanceExpenseTypeResponse,
    ClearanceExpenseTypeUpdate,
    CloneBrokerPriceListRequest,
    CloneConsultationRequest,
    CustomsConsultationCreate,
    CustomsConsultationResponse,
    CustomsConsultationUpdate,
    CustomsRecalculationResponse,
    LineVarianceComparison,
)
from modules.import_files.repository import codes_by_ids
from modules.customs_consultation.validators import (
    reject_cleared_not_null_fields,
    validate_broker_exists,
    validate_checklist_items,
    validate_expense_code_unique,
    validate_expense_type_currency,
    validate_price_list_currencies,
    validate_quote_item_currencies,
    validate_references,
)

logger = logging.getLogger(__name__)

# Recalculation line status codes (lines[].status).
LINE_STATUS_OK = "OK"
LINE_STATUS_TARIFF_MISSING = "TARIFF_MISSING"

# Error codes (HTTPException detail["code"]).
CUSTOMS_FX_RATE_MISSING = "CUSTOMS_FX_RATE_MISSING"
CONSULTATION_EXISTS = "CONSULTATION_EXISTS"
CUSTOMS_MIXED_CURRENCY = "CUSTOMS_MIXED_CURRENCY"


# ==============================================================================
# Clearance Expense Types Service
# ==============================================================================

def _normalize_expense_type(schema):
    """Tier-3: expense type category / default unit -> enum codes (unknown values unchanged)."""
    changes = {}
    if getattr(schema, "category", None) is not None:
        changes["category"] = enum_codes.normalize(enum_codes.BROKER_EXPENSE_CATEGORY, schema.category)
    if getattr(schema, "default_unit", None) is not None:
        changes["default_unit"] = enum_codes.normalize(enum_codes.PRICING_UNIT, schema.default_unit)
    return schema.model_copy(update=changes) if changes else schema


def _normalize_price_list(schema):
    """Tier-3: broker price list item category / unit -> enum codes (unknown values unchanged)."""
    items = getattr(schema, "items", None)
    if not items:
        return schema
    normalized = [
        item.model_copy(
            update={
                "category": enum_codes.normalize(enum_codes.BROKER_EXPENSE_CATEGORY, item.category),
                "unit_type": enum_codes.normalize(enum_codes.PRICING_UNIT, item.unit_type),
            }
        )
        for item in items
    ]
    return schema.model_copy(update={"items": normalized})


class ClearanceExpenseTypeService:

    @staticmethod
    def create_expense_type(
        db: Session, schema: ClearanceExpenseTypeCreate, user: Optional[str] = None
    ) -> ClearanceExpenseTypeResponse:
        explicit_code = bool(schema.expense_code and schema.expense_code.strip())
        if explicit_code:
            validate_expense_code_unique(db, schema.expense_code)
        if schema.default_currency:
            schema.default_currency = validate_expense_type_currency(db, schema.default_currency)
        normalized = _normalize_expense_type(schema)
        for attempt in range(1, 4):
            code = schema.expense_code if explicit_code else ClearanceExpenseTypeRepository.generate_expense_code(db)
            try:
                obj = ClearanceExpenseTypeRepository.create(db, normalized, code=code, user=user)
                db.commit()
                db.refresh(obj)
                return ClearanceExpenseTypeResponse.model_validate(obj)
            except IntegrityError:
                db.rollback()
                if not ClearanceExpenseTypeRepository.get_by_code(db, code):
                    raise
                if explicit_code or attempt == 3:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"كود نوع المصروف '{code}' مستخدم بالفعل، يرجى إعادة المحاولة.",
                    )
                continue
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def get_expense_type(db: Session, expense_id: int) -> ClearanceExpenseTypeResponse:
        return ClearanceExpenseTypeResponse.model_validate(get_or_404(db, ClearanceExpenseType, expense_id, "نوع المصروف"))

    @staticmethod
    def list_expense_types(
        db: Session,
        include_inactive: bool = False,
        category: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[ClearanceExpenseTypeResponse]:
        categories: Optional[List[str]] = None
        if category:
            code = enum_codes.normalize(enum_codes.BROKER_EXPENSE_CATEGORY, category)
            # Seeds only insert missing rows: existing rows keep legacy labels, so a code matches them too.
            categories = (
                enum_codes.legacy_values(enum_codes.BROKER_EXPENSE_CATEGORY, code)
                if enum_codes.is_code(enum_codes.BROKER_EXPENSE_CATEGORY, code)
                else [category]
            )
        items = ClearanceExpenseTypeRepository.get_all(
            db, include_inactive=include_inactive, categories=categories, search=search
        )
        return [ClearanceExpenseTypeResponse.model_validate(i) for i in items]

    @staticmethod
    def update_expense_type(
        db: Session, expense_id: int, schema: ClearanceExpenseTypeUpdate, user: Optional[str] = None
    ) -> ClearanceExpenseTypeResponse:
        obj = get_or_404(db, ClearanceExpenseType, expense_id, "نوع المصروف")
        reject_cleared_not_null_fields(ClearanceExpenseType, schema, "نوع المصروف")
        if schema.expense_code and schema.expense_code != obj.expense_code:
            validate_expense_code_unique(db, schema.expense_code, current_id=expense_id)
        if schema.default_currency:
            schema.default_currency = validate_expense_type_currency(db, schema.default_currency)
        verify_and_bump_version_or_409(obj, expected_version=schema.version, db=db)
        updated = ClearanceExpenseTypeRepository.update(db, obj, _normalize_expense_type(schema), user=user)
        db.commit()
        db.refresh(updated)
        return ClearanceExpenseTypeResponse.model_validate(updated)

    @staticmethod
    def delete_expense_type(
        db: Session,
        expense_id: int,
        user: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> ClearanceExpenseTypeResponse:
        obj = get_or_404(db, ClearanceExpenseType, expense_id, "نوع المصروف")
        verify_and_bump_version_or_409(obj, expected_version=expected_version, db=db)
        deleted = ClearanceExpenseTypeRepository.delete(db, obj, user=user)
        db.commit()
        db.refresh(deleted)
        return ClearanceExpenseTypeResponse.model_validate(deleted)


# ==============================================================================
# Broker Price Lists Service
# ==============================================================================

class BrokerPriceListService:

    @staticmethod
    def create_price_list(
        db: Session, schema: BrokerPriceListCreate, user: Optional[str] = None
    ) -> BrokerPriceListResponse:
        validate_broker_exists(db, schema.broker_id)
        expense_type_ids = [
            itm.expense_type_id
            for itm in (schema.items or [])
            if itm.expense_type_id is not None
        ]
        validate_references(db, expense_type_ids=expense_type_ids)
        if schema.items:
            validate_price_list_currencies(db, schema.items)
        normalized = _normalize_price_list(schema)
        for attempt in range(1, 4):
            code = BrokerPriceListRepository.generate_price_list_code(db)
            try:
                pl = BrokerPriceListRepository.create(db, normalized, code=code, user=user)
                db.commit()
                db.refresh(pl)
                return BrokerPriceListResponse.model_validate(pl)
            except IntegrityError:
                db.rollback()
                if not BrokerPriceListRepository.get_by_code(db, code):
                    raise
                if attempt == 3:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"كود قائمة الأسعار '{code}' مستخدم بالفعل، يرجى إعادة المحاولة.",
                    )
                continue
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def get_price_list(db: Session, price_list_id: int) -> BrokerPriceListResponse:
        return BrokerPriceListResponse.model_validate(get_or_404(db, BrokerPriceList, price_list_id, "قائمة أسعار المخلص"))

    @staticmethod
    def list_price_lists(
        db: Session,
        include_inactive: bool = False,
        broker_id: Optional[int] = None,
        search: Optional[str] = None,
    ) -> List[BrokerPriceListResponse]:
        lists = BrokerPriceListRepository.get_all(
            db, include_inactive=include_inactive, broker_id=broker_id, search=search
        )
        return [BrokerPriceListResponse.model_validate(pl) for pl in lists]

    @staticmethod
    def get_active_price_list_for_broker(
        db: Session, broker_id: int, target_date: Optional[date] = None
    ) -> Optional[BrokerPriceListResponse]:
        validate_broker_exists(db, broker_id)
        pl = BrokerPriceListRepository.get_active_by_broker(db, broker_id, target_date)
        if not pl:
            return None
        return BrokerPriceListResponse.model_validate(pl)

    @staticmethod
    def update_price_list(
        db: Session, price_list_id: int, schema: BrokerPriceListUpdate, user: Optional[str] = None
    ) -> BrokerPriceListResponse:
        pl = get_or_404(db, BrokerPriceList, price_list_id, "قائمة أسعار المخلص")
        reject_cleared_not_null_fields(BrokerPriceList, schema, "قائمة أسعار المخلص")
        if schema.broker_id is not None:
            validate_broker_exists(db, schema.broker_id)
        sent = schema.model_dump(exclude_unset=True)
        eff_from = schema.effective_from if "effective_from" in sent else pl.effective_from
        eff_to = schema.effective_to if "effective_to" in sent else pl.effective_to
        if eff_from and eff_to and eff_to < eff_from:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="تاريخ انتهاء السريان يجب أن يكون بعد أو يساوي تاريخ بدء السريان.",
            )
        if schema.items is not None:
            expense_type_ids = [
                itm.expense_type_id
                for itm in schema.items
                if itm.expense_type_id is not None
            ]
            validate_references(db, expense_type_ids=expense_type_ids)
            validate_price_list_currencies(db, schema.items)
        updated = BrokerPriceListRepository.update(db, pl, _normalize_price_list(schema), user=user)
        db.commit()
        db.refresh(updated)
        return BrokerPriceListResponse.model_validate(updated)

    @staticmethod
    def soft_delete_price_list(
        db: Session, price_list_id: int, user: Optional[str] = None
    ) -> BrokerPriceListResponse:
        pl = get_or_404(db, BrokerPriceList, price_list_id, "قائمة أسعار المخلص")
        deleted = BrokerPriceListRepository.soft_delete(db, pl, user=user)
        db.commit()
        db.refresh(deleted)
        return BrokerPriceListResponse.model_validate(deleted)

    @staticmethod
    def clone_price_list(
        db: Session, price_list_id: int, schema: CloneBrokerPriceListRequest, user: Optional[str] = None
    ) -> BrokerPriceListResponse:
        original = get_or_404(db, BrokerPriceList, price_list_id, "قائمة أسعار المخلص")

        eff_from = schema.effective_from or date.today()
        eff_to = schema.effective_to
        if eff_from and eff_to and eff_to < eff_from:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="تاريخ انتهاء السريان يجب أن يكون بعد أو يساوي تاريخ بدء السريان.",
            )

        target_code = schema.new_price_list_code
        if not target_code:
            target_code = f"{original.price_list_code}-COPY"
            idx = 2
            while db.query(BrokerPriceList).filter(BrokerPriceList.price_list_code == target_code).first():
                target_code = f"{original.price_list_code}-COPY{idx}"
                idx += 1
        else:
            existing = db.query(BrokerPriceList).filter(BrokerPriceList.price_list_code == target_code).first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"كود قائمة الأسعار '{target_code}' مستخدم بالفعل.",
                )

        new_pl = BrokerPriceList(
            price_list_code=target_code,
            title=schema.new_title,
            broker_id=original.broker_id,
            broker_name=original.broker_name,
            port_name=original.port_name,
            effective_from=schema.effective_from or date.today(),
            effective_to=schema.effective_to,
            version=original.version + 1,
            is_active=True,
            notes=schema.notes or f"Cloned from: {original.price_list_code}",
            cloned_from_id=original.price_list_id,
            cloned_from_code=original.price_list_code,
            created_by=user,
            updated_by=user,
        )
        db.add(new_pl)
        db.flush()

        for itm in original.items:
            db.add(
                BrokerPriceListItem(
                    price_list_id=new_pl.price_list_id,
                    expense_type_id=itm.expense_type_id,
                    expense_name=itm.expense_name,
                    category=itm.category,
                    unit_type=itm.unit_type,
                    standard_price=itm.standard_price,
                    currency=itm.currency,
                    min_price=itm.min_price,
                    max_price=itm.max_price,
                    notes=itm.notes,
                    is_active=itm.is_active,
                )
            )

        db.commit()
        db.refresh(new_pl)
        return BrokerPriceListResponse.model_validate(new_pl)


# ==============================================================================
# Customs Consultation Session Service
# ==============================================================================

@dataclass(frozen=True)
class _ChecklistCounts:
    total: int
    approved: int
    rejected: int
    blocking: int
    verified_any: bool


def _checklist_counts(items: List[CustomsChecklistItem]) -> _ChecklistCounts:
    return _ChecklistCounts(
        total=len(items),
        approved=sum(1 for i in items if i.status == "Approved"),
        rejected=sum(1 for i in items if i.status == "Rejected"),
        blocking=sum(1 for i in items if i.is_blocking_shipment and i.status == "Rejected"),
        verified_any=any(i.status == "Verified" for i in items),
    )


def _recompute_metrics(db_session: CustomsConsultationSession, fx: Optional[Any] = None) -> None:
    """Derive readiness %, blocking flag, overall status and broker fee total from the child rows.
    Called on writes only (create / update / clone): reads never mutate the entity."""
    c = _checklist_counts(db_session.checklist_items or [])
    has_blocking = c.blocking > 0
    readiness_pct = round((c.approved / c.total * 100.0) if c.total > 0 else 0.0, 1)

    overall_status = db_session.overall_status
    if has_blocking:
        overall_status = "Blocked"
    elif readiness_pct == 100.0 and c.total > 0:
        overall_status = "Clearance Ready"
    elif c.rejected > 0:
        overall_status = "Action Required"
    elif c.approved > 0 or c.verified_any:
        overall_status = "In Progress"

    db_session.readiness_percentage = readiness_pct
    db_session.has_blocking_issues = has_blocking
    db_session.overall_status = overall_status

    from modules.financial_settlement.service import SettlementFx, cairo_date, cairo_today
    if fx is None:
        from sqlalchemy.orm import object_session
        s = object_session(db_session)
        if s is not None:
            fx = SettlementFx(s, "commercial")

    on_date = cairo_date(db_session.created_at) if db_session.created_at else cairo_today()
    items = db_session.broker_quote_items or []
    if fx is not None:
        total_egp = sum(
            (
                Decimal(str(q.total_amount or 0)) * Decimal(str(fx.rate(q.currency, on_date)))
                for q in items
                if q.is_applicable
            ),
            Decimal("0"),
        )
    else:
        total_egp = sum(
            (Decimal(str(q.total_amount or 0)) for q in items if q.is_applicable),
            Decimal("0"),
        )
    db_session.total_broker_fees_egp = total_egp.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_response(
    db_session: CustomsConsultationSession, import_file_code: Optional[str]
) -> CustomsConsultationResponse:
    """Pure response builder: stored values plus counts derived from the child rows."""
    c = _checklist_counts(db_session.checklist_items or [])
    res = CustomsConsultationResponse.model_validate(db_session)
    res.total_documents_count = c.total
    res.approved_documents_count = c.approved
    res.blocking_issues_count = c.blocking
    res.applied_broker_items_count = sum(1 for q in (db_session.broker_quote_items or []) if q.is_applicable)
    res.import_file_code = import_file_code
    return res


def _import_file_code(db: Session, import_file_id: Optional[int]) -> Optional[str]:
    return codes_by_ids(db, [import_file_id]).get(import_file_id)


def _check_one_per_file(db: Session, import_file_id: int, consultation_id: Optional[int] = None) -> None:
    """One active consultation per import file: another one is a coded 409."""
    other = next(
        (c for c in CustomsConsultationRepository.get_all(db, import_file_id=import_file_id)
         if c.consultation_id != consultation_id),
        None,
    )
    if other is not None:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            CONSULTATION_EXISTS,
            "يوجد بالفعل دراسة استشارة جمركية محفوظة لهذا الملف. يرجى الذهاب لتعديل الدراسة الحالية بدلاً من إنشاء دراسة جديدة.",
            consultation_code=other.consultation_code,
            consultation_id=other.consultation_id,
        )


def _sync_file_side_effects(db: Session, import_file_id: Optional[int], modified_by: str) -> None:
    """Lifecycle stage + budget variance follow-ups. Failures are logged and never undo the saved study."""
    if not import_file_id:
        return
    from modules.financial_approval.service import evaluate_and_record_budget_variance_service
    from modules.lifecycle_board.service import sync_consultation_lifecycle_stage

    best_effort(db, sync_consultation_lifecycle_stage, f"Lifecycle stage sync for import file {import_file_id}",
                db, import_file_id)
    best_effort(db, evaluate_and_record_budget_variance_service,
                f"Budget variance evaluation for import file {import_file_id}", db, import_file_id,
                modified_by=modified_by)


class CustomsConsultationService:

    @staticmethod
    def _commit_and_respond(db: Session, db_session: CustomsConsultationSession) -> CustomsConsultationResponse:
        db.commit()
        db.refresh(db_session)
        return _to_response(db_session, _import_file_code(db, db_session.import_file_id))

    @staticmethod
    def create_consultation(
        db: Session, session_in: CustomsConsultationCreate, modified_by: str = "System"
    ) -> CustomsConsultationResponse:
        if session_in.broker_id is not None:
            validate_broker_exists(db, session_in.broker_id)
        validate_checklist_items(session_in.checklist_items)
        expense_type_ids = [
            q.expense_type_id
            for q in (session_in.broker_quote_items or [])
            if q.expense_type_id is not None
        ]
        validate_references(
            db,
            import_file_id=session_in.import_file_id,
            po_id=session_in.po_id,
            project_id=session_in.project_id,
            broker_price_list_id=session_in.broker_price_list_id,
            expense_type_ids=expense_type_ids,
        )
        if session_in.broker_quote_items:
            validate_quote_item_currencies(db, session_in.broker_quote_items)

        if session_in.import_file_id:
            _check_one_per_file(db, session_in.import_file_id)

        for attempt in range(1, 4):
            code = CustomsConsultationRepository.generate_consultation_code(db)
            try:
                db_session = CustomsConsultationRepository.create(db, session_in, code=code)
                db_session.created_by = db_session.updated_by = modified_by
                from modules.financial_settlement.service import SettlementFx
                _recompute_metrics(db_session, fx=SettlementFx(db, "commercial"))
                response = CustomsConsultationService._commit_and_respond(db, db_session)
                _sync_file_side_effects(db, db_session.import_file_id, modified_by)
                return response
            except IntegrityError:
                db.rollback()
                if not CustomsConsultationRepository.get_by_code(db, code):
                    raise
                if attempt == 3:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"كود الاستشارة الجمركية '{code}' مستخدم بالفعل، يرجى إعادة المحاولة.",
                    )
                continue
            except Exception:
                db.rollback()
                raise
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def get_consultation(db: Session, consultation_id: int) -> CustomsConsultationResponse:
        db_session = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")
        return _to_response(db_session, _import_file_code(db, db_session.import_file_id))

    @staticmethod
    def list_consultations(
        db: Session,
        include_inactive: bool = False,
        search: Optional[str] = None,
        broker_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        po_id: Optional[int] = None,
        project_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> List[CustomsConsultationResponse]:
        sessions = CustomsConsultationRepository.get_all(
            db,
            include_inactive=include_inactive,
            search=search,
            broker_id=broker_id,
            import_file_id=import_file_id,
            po_id=po_id,
            project_id=project_id,
            status=status,
        )
        codes = codes_by_ids(db, [s.import_file_id for s in sessions])
        return [_to_response(s, codes.get(s.import_file_id)) for s in sessions]

    @staticmethod
    def update_consultation(
        db: Session,
        consultation_id: int,
        update_in: CustomsConsultationUpdate,
        modified_by: str = "System",
    ) -> CustomsConsultationResponse:
        db_session = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")
        reject_cleared_not_null_fields(CustomsConsultationSession, update_in, "دراسة الاستشارة الجمركية")

        if update_in.broker_id is not None:
            validate_broker_exists(db, update_in.broker_id)
        if update_in.checklist_items is not None:
            validate_checklist_items(update_in.checklist_items)

        sent = update_in.model_dump(exclude_unset=True)
        expense_type_ids = (
            [q.expense_type_id for q in update_in.broker_quote_items if q.expense_type_id is not None]
            if update_in.broker_quote_items is not None
            else None
        )
        validate_references(
            db,
            import_file_id=update_in.import_file_id if "import_file_id" in sent else None,
            po_id=update_in.po_id if "po_id" in sent else None,
            project_id=update_in.project_id if "project_id" in sent else None,
            broker_price_list_id=update_in.broker_price_list_id if "broker_price_list_id" in sent else None,
            expense_type_ids=expense_type_ids,
        )
        if update_in.broker_quote_items is not None:
            validate_quote_item_currencies(db, update_in.broker_quote_items)

        if update_in.import_file_id and update_in.import_file_id != db_session.import_file_id and db_session.is_active:
            _check_one_per_file(db, update_in.import_file_id, consultation_id)

        verify_and_bump_version_or_409(db_session, expected_version=update_in.version, db=db)
        try:
            updated_session = CustomsConsultationRepository.update(db, db_session, update_in)
            updated_session.updated_by = modified_by
            from modules.financial_settlement.service import SettlementFx
            _recompute_metrics(updated_session, fx=SettlementFx(db, "commercial"))
            response = CustomsConsultationService._commit_and_respond(db, updated_session)
        except Exception:
            db.rollback()
            raise
        _sync_file_side_effects(db, updated_session.import_file_id, modified_by)
        return response

    @staticmethod
    def soft_delete_consultation(
        db: Session,
        consultation_id: int,
        modified_by: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> CustomsConsultationResponse:
        db_session = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")
        verify_and_bump_version_or_409(db_session, expected_version=expected_version, db=db)
        db_session.updated_by = modified_by
        CustomsConsultationRepository.soft_delete(db, db_session)
        return CustomsConsultationService._commit_and_respond(db, db_session)

    @staticmethod
    def restore_consultation(
        db: Session,
        consultation_id: int,
        modified_by: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> CustomsConsultationResponse:
        db_session = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")
        if db_session.import_file_id and not db_session.is_active:
            _check_one_per_file(db, db_session.import_file_id, consultation_id)
        verify_and_bump_version_or_409(db_session, expected_version=expected_version, db=db)
        db_session.updated_by = modified_by
        CustomsConsultationRepository.restore(db, db_session)
        return CustomsConsultationService._commit_and_respond(db, db_session)

    @staticmethod
    def clone_consultation(
        db: Session, consultation_id: int, schema: CloneConsultationRequest, modified_by: Optional[str] = None
    ) -> CustomsConsultationResponse:
        original = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")

        target_file_id = schema.target_import_file_id or original.import_file_id
        if target_file_id:
            require_active(db, ImportFile, target_file_id, "ملف الاستيراد")
            _check_one_per_file(db, target_file_id)

        target_code = schema.new_consultation_code
        if not target_code:
            target_code = f"{original.consultation_code}-COPY"
            idx = 2
            while db.query(CustomsConsultationSession).filter(CustomsConsultationSession.consultation_code == target_code).first():
                target_code = f"{original.consultation_code}-COPY{idx}"
                idx += 1
        else:
            existing = db.query(CustomsConsultationSession).filter(CustomsConsultationSession.consultation_code == target_code).first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"كود الاستشارة الجمركية '{target_code}' مستخدم بالفعل.",
                )

        new_sess = CustomsConsultationSession(
            consultation_code=target_code,
            title=schema.new_title,
            broker_id=original.broker_id,
            broker_name=original.broker_name,
            broker_contact_person=original.broker_contact_person,
            broker_price_list_id=original.broker_price_list_id,
            import_file_id=target_file_id,
            po_id=None,
            project_id=original.project_id,
            overall_status="Draft",
            has_blocking_issues=False,
            readiness_percentage=0.0,
            estimated_duties_egp=original.estimated_duties_egp,
            duty_breakdown_json=copy.deepcopy(original.duty_breakdown_json) if original.duty_breakdown_json is not None else None,
            total_broker_fees_egp=original.total_broker_fees_egp,
            notes=schema.notes or f"Cloned from: {original.consultation_code}",
            is_active=True,
            cloned_from_id=original.consultation_id,
            cloned_from_code=original.consultation_code,
            created_by=modified_by,
            updated_by=modified_by,
        )
        db.add(new_sess)
        db.flush()

        if schema.copy_checklist_items:
            for chk in original.checklist_items:
                db.add(
                    CustomsChecklistItem(
                        consultation_id=new_sess.consultation_id,
                        document_type=chk.document_type,
                        hs_code=chk.hs_code,
                        is_required=chk.is_required,
                        required_text=chk.required_text,
                        responsible_party=chk.responsible_party,
                        is_blocking_shipment=chk.is_blocking_shipment,
                        status="Pending",
                        remarks=chk.remarks,
                        regulatory_agency=chk.regulatory_agency,
                        corrective_action_required=chk.corrective_action_required,
                    )
                )

        if schema.copy_broker_quote_items:
            for quote_item in original.broker_quote_items:
                db.add(
                    CustomsBrokerQuoteItem(
                        consultation_id=new_sess.consultation_id,
                        expense_type_id=quote_item.expense_type_id,
                        expense_name=quote_item.expense_name,
                        category=quote_item.category,
                        unit_type=quote_item.unit_type,
                        unit_price=quote_item.unit_price,
                        currency=quote_item.currency,
                        qty=quote_item.qty,
                        is_applicable=quote_item.is_applicable,
                        total_amount=quote_item.total_amount,
                        notes=quote_item.notes,
                    )
                )

        db.flush()
        db.expire(new_sess, ["checklist_items", "broker_quote_items"])
        from modules.financial_settlement.service import SettlementFx
        _recompute_metrics(new_sess, fx=SettlementFx(db, "commercial"))
        return CustomsConsultationService._commit_and_respond(db, new_sess)

    @staticmethod
    def approve_consultation(
        db: Session,
        consultation_id: int,
        approved_by: str,
        expected_version: Optional[int] = None,
    ) -> CustomsConsultationResponse:
        """Explicitly approve a customs consultation session (sets approved_at/approved_by; keeps overall_status intact)."""
        from datetime import datetime, timezone
        from modules.audit_logs.service import AuditLogService
        from modules.common.system_messages import msg, render_en

        db_session = get_or_404(
            db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية", active_only=True
        )
        verify_and_bump_version_or_409(db_session, expected_version=expected_version, db=db)
        actor = (approved_by or "").strip() or "System"
        now = datetime.now(timezone.utc)
        old_data = {
            "approved_at": db_session.approved_at.isoformat() if db_session.approved_at else None,
            "approved_by": db_session.approved_by,
        }
        db_session.approved_at = now
        db_session.approved_by = actor
        db_session.updated_by = actor
        db.commit()
        db.refresh(db_session)

        def _write_audit() -> None:
            m = msg("CC_CONSULTATION_APPROVED", consultation_code=db_session.consultation_code, approved_by=actor)
            AuditLogService(db).log_activity(
                entity_type="CustomsConsultationSession",
                entity_id=db_session.consultation_id,
                entity_code=db_session.consultation_code,
                action="APPROVE",
                old_data=old_data,
                new_data={
                    "approved_at": now.isoformat(),
                    "approved_by": actor,
                    "overall_status": db_session.overall_status,
                    "summary": render_en(m.code, m.params, "note"),
                },
                performed_by=actor,
            )
            db.commit()

        best_effort(db, _write_audit, f"Approve consultation audit log {db_session.consultation_code}")
        db.refresh(db_session)
        return _to_response(db_session, _import_file_code(db, db_session.import_file_id))

    @staticmethod
    def estimate_duties_service(
        db: Session,
        consultation_id: int,
        request: Any,
        modified_by: str = "System",
    ) -> Any:
        """
        ACC1-T05: Central engine calculates and writes estimated_duties_egp for the consultation study.
        """
        from modules.customs_tariff.service import simulate_import_file_customs_duty_service

        db_session = get_or_404(db, CustomsConsultationSession, consultation_id, "دراسة الاستشارة الجمركية")
        if not db_session.import_file_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="يجب ربط الاستشارة بملف استيراد لاحتساب الرسوم التقديرية.",
            )

        sim_req = request.model_copy(update={"save_to_consultation": False}) if hasattr(request, "model_copy") else request
        sim_res = simulate_import_file_customs_duty_service(
            db, db_session.import_file_id, sim_req
        )

        bump_version_only(db_session, db=db)
        db_session.estimated_duties_egp = Decimal(str(sim_res.breakdown.grand_total_payable_egp)).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        db_session.duty_breakdown_json = sim_res.breakdown.model_dump(mode="json")
        db_session.updated_by = modified_by
        db.commit()
        db.refresh(db_session)
        _sync_file_side_effects(db, db_session.import_file_id, modified_by)
        return sim_res

    @staticmethod
    def recalculate_from_reconciliation_service(
        db: Session,
        import_file_id: int,
        exchange_rate: Optional[float] = None,
        freight_egp: Optional[float] = None,
        insurance_egp: Optional[float] = None,
        estimate_date: Optional[date] = None,
        preliminary_exchange_rate: Optional[float] = None,
    ) -> CustomsRecalculationResponse:
        """Customs duties/taxes of the final reconciled invoice vs the preliminary PO lines (BP-009).

        Every rate comes from the HS tariff record valid on the estimate date, through the shared
        multi-item engine (``customs_tariff.service.estimate_multi_item_customs_duty_service``). A line
        without an HS code or without a tariff valid on that date gets ``status=TARIFF_MISSING``, zero
        taxes, and is excluded from every total: no fallback rate is ever used.
        """
        from modules.customs_tariff import repository as tariff_repository

        imp_file = get_or_404(db, ImportFile, import_file_id, "ملف الشحنة")

        calc_date = estimate_date or date.today()
        freight_provided = freight_egp is not None
        insurance_provided = insurance_egp is not None

        freight_val = _num(freight_egp) if freight_provided else 0.0
        ins_val = _num(insurance_egp) if insurance_provided else 0.0

        messages = []
        if not freight_provided:
            messages.append(to_item("RECALC_FREIGHT_MISSING", severity="warning"))

        reconciliation = CustomsConsultationRepository.latest_reconciliation(db, import_file_id)
        final_items = [
            i for i in ((reconciliation.reconciled_invoice_items or []) if reconciliation else []) if isinstance(i, dict)
        ]
        is_reconciled = bool(
            reconciliation and final_items and (
                reconciliation.is_safe_for_certification
                or reconciliation.overall_status in ("FULLY_MATCHED", "RECONCILED", "APPROVED")
            )
        )
        po_lines = CustomsConsultationRepository.active_po_line_items(db, import_file_id)
        lines = _build_lines(final_items, [_po_side(line) for line in po_lines])

        # One tariff lookup per distinct HS code (the engine re-reads the same rows for the rates).
        tariff_found: Dict[str, bool] = {}
        for line in lines:
            if line.hs_code and line.hs_code not in tariff_found:
                tariff_found[line.hs_code] = (
                    tariff_repository.get_active_tariff_on_date(db, line.hs_code, calc_date, strict=True) is not None
                )
            if not line.hs_code or not tariff_found[line.hs_code]:
                line.status = LINE_STATUS_TARIFF_MISSING

        # Each side in its own currency: preliminary = PO currency, final = reconciled invoice currency.
        prelim_currency = _po_currency(po_lines) or imp_file.estimated_cost_currency or None
        final_currency = (reconciliation.currency if final_items else None) or prelim_currency
        if not lines:  # nothing to price: no PO lines and no invoice rows
            p_rate = f_rate = 0.0
            p_source = f_source = "table"
        else:
            f_manual = float(exchange_rate) if exchange_rate and exchange_rate > 0 else None
            p_manual = float(preliminary_exchange_rate) if preliminary_exchange_rate and preliminary_exchange_rate > 0 else None
            if final_currency == prelim_currency and p_manual is None:
                p_manual = f_manual  # one currency: the manual rate covers both sides
            f_rate = f_manual or _resolve_customs_rate(db, final_currency, calc_date)
            p_rate = p_manual or (
                f_rate if final_currency == prelim_currency and f_manual is None
                else _resolve_customs_rate(db, prelim_currency, calc_date)
            )
            p_source = "manual" if p_manual else "table"
            f_source = "manual" if f_manual else "table"

        # Two engine runs: freight / insurance are allocated by value share within each side.
        file_incoterm = getattr(imp_file, "incoterm_code", None)
        prelim = _engine_taxes(db, lines, "prelim", prelim_currency, p_rate, freight_val, ins_val, calc_date, incoterm=file_incoterm)
        final = _engine_taxes(db, lines, "final", final_currency, f_rate, freight_val, ins_val, calc_date, incoterm=file_incoterm)

        total_p, total_f = _Side(), _Side()
        comparison: List[LineVarianceComparison] = []
        for idx, line in enumerate(lines):
            p = _Side.of(line.prelim.value_fc * p_rate, prelim.get(idx))
            f = _Side.of(line.final.value_fc * f_rate, final.get(idx))
            rate_src = final.get(idx) or prelim.get(idx)
            if line.status == LINE_STATUS_OK:
                total_p.add(p)
                total_f.add(f)
            comparison.append(
                LineVarianceComparison(
                    item_name=line.item_name,
                    hs_code=line.hs_code or "",
                    country_of_origin=line.origin,
                    status=line.status,
                    preliminary_qty=line.prelim.qty,
                    final_qty=line.final.qty,
                    qty_variance=round(line.final.qty - line.prelim.qty, 2),
                    preliminary_unit_price=line.prelim.price,
                    final_unit_price=line.final.price,
                    unit_price_variance=round(line.final.price - line.prelim.price, 2),
                    duty_rate_pct=float(rate_src.customs_duty_rate) if rate_src else 0.0,
                    vat_rate_pct=float(rate_src.vat_rate) if rate_src else 0.0,
                    **_side_fields(p, f, rounded_taxes=False),
                )
            )

        taxes_variance = round(total_f.taxes - total_p.taxes, 2)
        pct_change = round((taxes_variance / total_p.taxes * 100.0), 2) if total_p.taxes > 0 else 0.0
        forecast_status = "Exact Match"
        if taxes_variance > 0:
            forecast_status = "Increased Cost"
        elif taxes_variance < 0:
            forecast_status = "Reduced Cost"

        return CustomsRecalculationResponse(
            import_file_id=import_file_id,
            import_file_code=imp_file.import_file_code,
            final_invoice_number=(reconciliation.final_invoice_number if final_items else None) or imp_file.pi_number,
            reconciliation_session_id=reconciliation.session_id if final_items else None,
            is_reconciled=is_reconciled,
            source_description="الفاتورة وقائمة التعبئة النهائية المعتمدة" if is_reconciled else "أمر الشراء التقديري (مبدئي)",
            exchange_rate=round(f_rate, 4),
            preliminary_exchange_rate=round(p_rate, 4),
            preliminary_currency=prelim_currency,
            final_currency=final_currency,
            exchange_rate_source=f_source,
            preliminary_exchange_rate_source=p_source,
            estimate_date=calc_date,
            freight_provided=freight_provided,
            insurance_provided=insurance_provided,
            **_side_fields(total_p, total_f, rounded_taxes=True),
            variance_percentage=pct_change,
            forecast_status=forecast_status,
            tariff_missing_lines_count=sum(1 for line in lines if line.status == LINE_STATUS_TARIFF_MISSING),
            comparison_lines=comparison,
            messages=messages,
        )


# ==============================================================================
# Customs re-estimation helpers (CC-01)
# ==============================================================================

@dataclass
class _Values:
    """Quantity / unit price / foreign-currency value of one side of a line."""
    qty: float
    price: float
    value_fc: float


@dataclass
class _PoLine:
    item_id: int
    item_code: Optional[str]
    name: str
    hs_code: Optional[str]
    origin: Optional[str]
    values: _Values


@dataclass
class _RecalcLine:
    item_name: str
    hs_code: Optional[str]
    origin: Optional[str]
    prelim: _Values
    final: _Values
    status: str = LINE_STATUS_OK


@dataclass
class _Side:
    """EGP amounts of one side (preliminary or final) of a line or of the totals."""
    fob: float = 0.0
    cif: float = 0.0
    duty: float = 0.0
    vat: float = 0.0
    taxes: float = 0.0

    @classmethod
    def of(cls, fob: float, breakdown: Any) -> "_Side":
        if breakdown is None:
            return cls(fob=fob)
        return cls(
            fob=fob,
            cif=float(breakdown.cif_value_egp),
            duty=float(breakdown.duty_egp),
            vat=float(breakdown.vat_egp),
            taxes=round(_line_total(breakdown), 2),
        )

    def add(self, other: "_Side") -> None:
        self.fob += other.fob
        self.cif += other.cif
        self.duty += other.duty
        self.vat += other.vat
        self.taxes += other.taxes


def _side_fields(p: _Side, f: _Side, rounded_taxes: bool) -> Dict[str, float]:
    """preliminary_* / final_* / *_variance_egp fields shared by a line and the response totals."""
    r = (lambda x: round(x, 2)) if rounded_taxes else (lambda x: x)
    return {
        "preliminary_fob_egp": round(p.fob, 2),
        "final_fob_egp": round(f.fob, 2),
        "fob_variance_egp": round(f.fob - p.fob, 2),
        "preliminary_cif_egp": round(p.cif, 2),
        "final_cif_egp": round(f.cif, 2),
        "cif_variance_egp": round(f.cif - p.cif, 2),
        "preliminary_duty_egp": r(p.duty),
        "final_duty_egp": r(f.duty),
        "duty_variance_egp": round(f.duty - p.duty, 2),
        "preliminary_vat_egp": r(p.vat),
        "final_vat_egp": r(f.vat),
        "vat_variance_egp": round(f.vat - p.vat, 2),
        "preliminary_total_taxes_egp": r(p.taxes),
        "final_total_taxes_egp": r(f.taxes),
        "total_taxes_variance_egp": round(f.taxes - p.taxes, 2),
    }


def _clean_hs(hs: Optional[str]) -> str:
    return (hs or "").replace(".", "").strip()


def _num(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _po_side(line: Any) -> _PoLine:
    qty = _num(line.quantity)
    price = _num(line.unit_price)
    po = line.purchase_order
    return _PoLine(
        item_id=line.item_id,
        item_code=(line.item_code or "").strip() or None,
        name=display_description(line, lang="ar") or line.item_code or "",
        hs_code=line.tariff.hs_code if line.tariff else None,
        origin=line.country_of_origin or (po.country_of_origin if po else None),
        values=_Values(qty=qty, price=price, value_fc=_num(line.total_price) or qty * price),
    )


class _PoLineIndex:
    """PO lines indexed once by item id, item code and HS code. A line not matched yet wins over one
    already used by an earlier invoice row."""

    def __init__(self, po_lines: List[_PoLine]):
        self.by_id: Dict[int, List[_PoLine]] = {}
        self.by_code: Dict[str, List[_PoLine]] = {}
        self.by_hs: Dict[str, List[_PoLine]] = {}
        for p in po_lines:
            self.by_id.setdefault(p.item_id, []).append(p)
            if p.item_code:
                self.by_code.setdefault(p.item_code, []).append(p)
            if _clean_hs(p.hs_code):
                self.by_hs.setdefault(_clean_hs(p.hs_code), []).append(p)
        self.used: set = set()

    def match(self, final_item: Dict[str, Any]) -> Optional[_PoLine]:
        po_item_id = final_item.get("po_item_id")
        item_code = str(final_item.get("item_code") or "").strip()
        hs = _clean_hs(str(final_item.get("hs_code") or ""))
        for candidates in (
            self.by_id.get(po_item_id, []) if isinstance(po_item_id, int) else [],
            self.by_code.get(item_code, []) if item_code else [],
            # HS fallback never pairs two different item codes (a new item that shares an HS code).
            [p for p in self.by_hs.get(hs, []) if not (item_code and p.item_code and p.item_code != item_code)] if hs else [],
        ):
            if not candidates:
                continue
            # The most specific key that finds PO lines decides: if they are all used already (a split
            # invoice row), the row has no preliminary counterpart; it never falls back to a looser key.
            chosen = next((p for p in candidates if p.item_id not in self.used), None)
            if chosen is not None:
                self.used.add(chosen.item_id)
            return chosen
        return None


_NOTHING = _Values(qty=0.0, price=0.0, value_fc=0.0)


def _build_lines(final_items: List[Dict[str, Any]], po_lines: List[_PoLine]) -> List[_RecalcLine]:
    """One line per invoice row (preliminary side = its matched PO line, or nothing for a new / split-off
    row), then one preliminary-only line per PO line no invoice row matched (dropped item), so each side's
    total is complete. Without a reconciled invoice the PO lines are both sides."""
    if not final_items:
        return [
            _RecalcLine(item_name=p.name, hs_code=p.hs_code, origin=p.origin, prelim=p.values, final=p.values)
            for p in po_lines
        ]

    index = _PoLineIndex(po_lines)
    lines = []
    for item in final_items:
        qty = _num(item.get("final_quantity", item.get("quantity")))
        price = _num(item.get("final_unit_price") or item.get("unit_price"))
        final = _Values(qty=qty, price=price, value_fc=_num(item.get("total_price") or item.get("total_amount")) or qty * price)
        matched = index.match(item)
        lines.append(
            _RecalcLine(
                item_name=str(item.get("item_name") or item.get("description") or item.get("item_code") or ""),
                hs_code=str(item.get("hs_code") or "").strip() or (matched.hs_code if matched else None),
                origin=item.get("country_of_origin") or item.get("origin_country") or (matched.origin if matched else None),
                prelim=matched.values if matched else _NOTHING,
                final=final,
            )
        )
    for p in po_lines:
        if p.item_id not in index.used:
            lines.append(_RecalcLine(item_name=p.name, hs_code=p.hs_code, origin=p.origin, prelim=p.values, final=_NOTHING))
    return lines


def _po_currency(po_lines: List[Any]) -> Optional[str]:
    """The single currency of the preliminary PO lines; several currencies -> coded 409 (no silent mix)."""
    found = sorted({line.purchase_order.currency.currency_code for line in po_lines
                    if line.purchase_order is not None and line.purchase_order.currency is not None})
    if len(found) > 1:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            CUSTOMS_MIXED_CURRENCY,
            f"أوامر الشراء المرتبطة بالملف بعملات مختلفة ({', '.join(found)}). لا يمكن إعادة الاحتساب بعملة واحدة.",
            currencies=", ".join(found),
        )
    return found[0] if found else None


def _resolve_customs_rate(db: Session, currency: Optional[str], on_date: date) -> float:
    """Customs exchange rate (EGP per unit) from the currency rate table, valid on ``on_date``.
    CurrencyService answers a built-in fallback (no rate row, ``rate_id`` None) when no rate is
    configured: that is a hard-coded number, so it is refused here with 409."""
    from modules.currencies.service import CurrencyService

    code = enum_codes.normalize_currency(currency) if currency else None
    if code == "EGP":
        return 1.0
    rate_id = None
    rate = 0.0
    if code:
        try:
            rate, _, rate_id = CurrencyService(db)._get_rate_to_egp(code, rate_type="customs", as_of_date=on_date)
        except HTTPException as exc:
            if exc.status_code not in (status.HTTP_404_NOT_FOUND, status.HTTP_409_CONFLICT):  # unregistered currency / missing rate -> coded 409 below
                raise
    if rate_id is None or not rate or rate <= 0:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            CUSTOMS_FX_RATE_MISSING,
            (
                f"لا يوجد سعر صرف جمركي مسجل للعملة {code or '-'} بتاريخ {on_date.isoformat()}. "
                "يرجى تسجيل سعر الصرف الجمركي أو إدخاله يدوياً في الطلب."
            ),
            currency=code,
            on_date=on_date.isoformat(),
        )
    return float(rate)


def _engine_taxes(
    db: Session,
    lines: List[_RecalcLine],
    side: str,
    currency: Optional[str],
    fx_rate: float,
    freight_egp: float,
    insurance_egp: float,
    on_date: date,
    incoterm: Optional[str] = None,
) -> Dict[int, Any]:
    """Run the shared customs engine for one side ("prelim" / "final") over the lines that have a tariff
    and a positive value. Returns line index -> MultiItemCustomsLineBreakdown.

    Freight and insurance are the amounts the user entered (EGP), allocated by value share; no statutory
    deemed percentage is added (deemed rates 0), which keeps CIF = FOB + entered freight + insurance.
    Lines left out (TARIFF_MISSING) keep their own value share: the engine only receives the part of the
    freight / insurance that belongs to the lines it prices."""
    from modules.customs_tariff.schemas import MultiItemCustomsEstimateLine, MultiItemCustomsEstimateRequest
    from modules.customs_tariff.service import estimate_multi_item_customs_duty_service

    engine_lines = []
    all_value = 0.0
    priced_value = 0.0
    for idx, line in enumerate(lines):
        value = (line.prelim if side == "prelim" else line.final).value_fc
        if value > 0:
            all_value += value
        if line.status != LINE_STATUS_OK or value <= 0:
            continue
        priced_value += value
        engine_lines.append(
            MultiItemCustomsEstimateLine(
                line_no=idx,
                hs_code=line.hs_code,
                value_fc=Decimal(str(value)),
                origin_country=line.origin,
            )
        )
    if not engine_lines:
        return {}
    share = priced_value / all_value if priced_value != all_value else 1.0

    request = MultiItemCustomsEstimateRequest(
        currency=currency or "EGP",
        exchange_rate=Decimal(str(fx_rate)),
        freight_egp=Decimal(str(freight_egp * share)),
        insurance_egp=Decimal(str(insurance_egp * share)),
        has_freight_document=True,
        has_insurance_document=True,
        deemed_freight_rate=Decimal("0"),
        deemed_insurance_rate=Decimal("0"),
        estimate_date=on_date,
        incoterm=incoterm,
        lines=engine_lines,
    )
    breakdown = estimate_multi_item_customs_duty_service(db, request)
    return {b.line_no: b for b in breakdown.lines}


def _line_total(b: Any) -> float:
    return float(
        b.duty_egp + b.schedule_tax_egp + b.customs_service_fee_egp + b.vat_egp
        + b.development_fee_egp + b.import_fee_egp
    )
