import math
import time
import threading
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Dict, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.errors import CodedHTTPException

from modules.common.clock import cairo_today
from modules.common.audit_stamp import SYSTEM_ACTOR, set_updated_info
from modules.common.decimal_money import MONEY_QUANTUM, RATE_QUANTUM, q_money, to_decimal
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.repository import CurrencyRepository
from modules.currencies.schemas import (
    CurrencyCreate,
    CurrencyResponse,
    CurrencyUpdate,
    ExchangeRateCreate,
    ExchangeRateResponse,
)
from modules.currencies.validators import CurrencyValidator

_CURRENCIES_CACHE: Dict[bool, Tuple[float, List[CurrencyResponse]]] = {}
_RATE_CACHE: Dict[Tuple[str, str, date], Tuple[float, float, Optional[date], Optional[int]]] = {}
_CURRENCY_CACHE_LOCK = threading.Lock()
_CURRENCY_CACHE_TTL = 300.0  # 5 minutes

# Uppercased ExchangeRate.created_by values produced by automated syncs or seeders.
# Any other non-blank actor on an active same-day row is treated as a manual rate
# that must not be overwritten by CBE sync/import without explicit confirmation.
NON_MANUAL_RATE_ACTORS = frozenset({
    "CBE_AUTO_SYNC",
    "CBE_EXCEL_IMPORT",
    "CBE_SYNC",
    "NAFEZA_SYNC",
    "SYSTEM",
    "SEED",
})


def is_manual_exchange_rate(rate: Optional[ExchangeRate]) -> bool:
    """Returns True if an active exchange rate row should be protected as manual.

    Fails closed: unattributed rows (created_by is None, empty, or whitespace)
    are treated as manual and protected unless explicitly attributed to a known
    automated sync/seeder actor.
    """
    if rate is None:
        return False
    actor = (rate.created_by or "").strip().upper()
    if not actor:
        return True
    return actor not in NON_MANUAL_RATE_ACTORS


def _to_exact_decimal(value) -> Decimal:
    """Converts a numeric input into Decimal without rounding or float noise."""
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid exchange rate value.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"Non-finite exchange rate value: {value}")
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite exchange rate value: {value}")
        return Decimal(str(value))
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal exchange rate value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite exchange rate value: {value}")
    return dec


def _format_fx_rate(rate: Decimal) -> str:
    """Format an FX rate with 4 decimals when exact to 4dp, else full trimmed precision (up to 8dp)."""
    if rate == rate.quantize(Decimal("0.0001")):
        return f"{rate:.4f}"
    return f"{rate.normalize():f}"


def clear_currency_cache():
    """Invalidates the in-memory currency and exchange rate cache."""
    with _CURRENCY_CACHE_LOCK:
        _CURRENCIES_CACHE.clear()
        _RATE_CACHE.clear()


class CurrencyService:

    def __init__(self, db: Session):
        self.db = db
        self.repo = CurrencyRepository(db)
        self.validator = CurrencyValidator(db)

    def get_all_currencies(
        self, include_inactive: bool = False, search: Optional[str] = None
    ) -> List[CurrencyResponse]:
        now = time.time()
        # Fast-path cache for standard list fetches without ad-hoc search
        if not search:
            with _CURRENCY_CACHE_LOCK:
                cached = _CURRENCIES_CACHE.get(include_inactive)
                if cached is not None:
                    cached_time, cached_items = cached
                    if now - cached_time < _CURRENCY_CACHE_TTL:
                        return list(cached_items)

        currencies = self.repo.get_all_currencies(include_inactive=include_inactive, search=search)
        result = []
        for c in currencies:
            latest_rate = self.repo.get_latest_rate(c.currency_id, target_date=cairo_today())
            c_resp = CurrencyResponse(
                currency_id=c.currency_id,
                version=c.version,
                currency_code=c.currency_code,
                currency_name=c.currency_name,
                currency_symbol=c.currency_symbol,
                is_base_currency=c.is_base_currency,
                decimal_places=c.decimal_places,
                is_active=c.is_active,
                created_at=c.created_at,
                updated_at=c.updated_at,
                latest_commercial_rate=float(latest_rate.commercial_rate) if latest_rate else (1.0 if c.is_base_currency else None),
                latest_customs_rate=float(latest_rate.customs_rate) if latest_rate else (1.0 if c.is_base_currency else None),
            )
            result.append(c_resp)

        if not search:
            with _CURRENCY_CACHE_LOCK:
                _CURRENCIES_CACHE[include_inactive] = (now, list(result))

        return result

    def get_currency_by_id(self, currency_id: int) -> CurrencyResponse:
        c = self.validator.validate_currency_exists(currency_id)
        latest_rate = self.repo.get_latest_rate(c.currency_id, target_date=cairo_today())
        rates_history = self.repo.get_rates_history(c.currency_id)

        rates_resp = [
            ExchangeRateResponse(
                rate_id=r.rate_id,
                version=r.version,
                currency_id=r.currency_id,
                commercial_rate=float(r.commercial_rate),
                customs_rate=float(r.customs_rate),
                effective_date=r.effective_date,
                is_active=r.is_active,
                created_at=r.created_at,
                created_by=r.created_by,
            )
            for r in rates_history
        ]

        return CurrencyResponse(
            currency_id=c.currency_id,
            version=c.version,
            currency_code=c.currency_code,
            currency_name=c.currency_name,
            currency_symbol=c.currency_symbol,
            is_base_currency=c.is_base_currency,
            decimal_places=c.decimal_places,
            is_active=c.is_active,
            created_at=c.created_at,
            updated_at=c.updated_at,
            latest_commercial_rate=float(latest_rate.commercial_rate) if latest_rate else (1.0 if c.is_base_currency else None),
            latest_customs_rate=float(latest_rate.customs_rate) if latest_rate else (1.0 if c.is_base_currency else None),
            exchange_rates=rates_resp,
        )

    def create_currency(self, data: CurrencyCreate, actor: str = SYSTEM_ACTOR) -> Currency:
        self.validator.validate_no_duplicate_code(data.currency_code)
        if data.is_base_currency:
            self.validator.validate_no_second_base_currency(data.is_base_currency)
        created = self.repo.create_currency(data, actor=actor)
        clear_currency_cache()
        return created

    def update_currency(self, currency_id: int, data: CurrencyUpdate, actor: str = SYSTEM_ACTOR) -> Currency:
        currency = self.validator.validate_currency_exists(currency_id)
        from modules.common.record_version import check_version_precondition, verify_and_bump_version
        check_version_precondition(currency, data.version, table_name="currencies")
        if data.is_base_currency is True:
            self.validator.validate_no_second_base_currency(data.is_base_currency, exclude_id=currency_id)
        verify_and_bump_version(currency, data.version, table_name="currencies", db=self.db)

        set_updated_info(currency, actor)
        updated = self.repo.update_currency(currency, data)
        clear_currency_cache()
        return updated

    def soft_delete_currency(self, currency_id: int, actor: str = SYSTEM_ACTOR) -> Currency:
        currency = self.validator.validate_currency_exists(currency_id)
        from modules.common.record_version import bump_version_only
        bump_version_only(currency, table_name="currencies")

        set_updated_info(currency, actor)
        deleted = self.repo.soft_delete_currency(currency)
        clear_currency_cache()
        return deleted

    def restore_currency(self, currency_id: int, actor: str = SYSTEM_ACTOR) -> Currency:
        currency = self.validator.validate_currency_exists(currency_id)
        from modules.common.record_version import bump_version_only
        bump_version_only(currency, table_name="currencies")

        set_updated_info(currency, actor)
        restored = self.repo.restore_currency(currency)
        clear_currency_cache()
        return restored

    def add_exchange_rate(self, data: ExchangeRateCreate, actor: str = SYSTEM_ACTOR) -> ExchangeRateResponse:
        self.validator.validate_currency_exists(data.currency_id)
        self.validator.validate_no_active_rate(data.currency_id, data.effective_date, replace=data.replace)
        replaced_via_cas = False
        if data.replace:
            existing_rate = (
                self.db.query(ExchangeRate)
                .filter(
                    ExchangeRate.currency_id == data.currency_id,
                    ExchangeRate.effective_date == data.effective_date,
                    ExchangeRate.is_active.is_(True),
                )
                .first()
            )
            if existing_rate:
                from modules.common.record_version import verify_and_bump_version
                verify_and_bump_version(existing_rate, data.version, table_name="exchange_rates", db=self.db)
                replaced_via_cas = True
        rate = self.repo.add_exchange_rate(data, bump_replaced_version=not replaced_via_cas, actor=actor)
        clear_currency_cache()
        return ExchangeRateResponse(
            rate_id=rate.rate_id,
            version=rate.version,
            currency_id=rate.currency_id,
            commercial_rate=float(rate.commercial_rate),
            customs_rate=float(rate.customs_rate),
            effective_date=rate.effective_date,
            is_active=rate.is_active,
            created_at=rate.created_at,
            created_by=rate.created_by,
        )

    # ─── Multi-Currency Conversion Engine Methods ─────────────────────────────

    def get_exact_rate_to_egp(
        self,
        currency_code: str,
        rate_type: str = "commercial",
        as_of_date: Optional[date] = None,
        *,
        bypass_cache: bool = False,
    ) -> tuple[Decimal, Optional[date], Optional[int]]:
        """Return the unrounded Decimal rate to EGP, effective date, and rate_id.

        When ``bypass_cache=True``, reads directly from the database without
        reading or populating ``_RATE_CACHE``.
        """
        code = currency_code.upper().strip()
        ref_date = as_of_date or cairo_today()
        if code == "EGP":
            return Decimal("1"), ref_date, None

        rtype = (rate_type or "commercial").lower().strip()
        cache_key = (code, rtype, ref_date)
        now = time.time()
        if not bypass_cache:
            with _CURRENCY_CACHE_LOCK:
                cached_rate = _RATE_CACHE.get(cache_key)
                if cached_rate is not None:
                    cached_time, rate_val, eff_date, rate_id = cached_rate
                    if now - cached_time < _CURRENCY_CACHE_TTL:
                        return _to_exact_decimal(rate_val), eff_date, rate_id

        currency = self.repo.get_currency_by_code(code)
        if not currency or not currency.is_active:
            raise CodedHTTPException(
                status.HTTP_404_NOT_FOUND,
                "CURRENCY_NOT_FOUND",
                f"العملة الكود '{code}' غير مسجلة في النظام.",
                currency=code,
            )

        exact_row = self.repo.get_latest_rate_exact(currency.currency_id, target_date=ref_date)
        if not exact_row:
            as_of_str = ref_date.isoformat() if isinstance(ref_date, (date, datetime)) else str(ref_date)
            raise CodedHTTPException(
                status.HTTP_409_CONFLICT,
                "CURRENCY_RATE_MISSING",
                f"لا يوجد سعر صرف مسجل للعملة '{code}' من نوع '{rate_type}' بتاريخ {ref_date}.",
                currency=code,
                rate_type=rate_type,
                as_of_date=as_of_str,
            )

        rate_dec = exact_row.commercial_rate if rtype == "commercial" else exact_row.customs_rate
        eff_date = exact_row.rate.effective_date
        rate_id = exact_row.rate.rate_id
        if not bypass_cache and rate_dec.is_finite() and rate_dec > Decimal("0"):
            with _CURRENCY_CACHE_LOCK:
                _RATE_CACHE[cache_key] = (now, float(rate_dec), eff_date, rate_id)
        return rate_dec, eff_date, rate_id

    def _get_rate_to_egp(
        self,
        currency_code: str,
        rate_type: str = "commercial",
        as_of_date: Optional[date] = None,
        *,
        bypass_cache: bool = False,
    ) -> tuple[float, Optional[date], Optional[int]]:
        rate_dec, eff_date, rate_id = self.get_exact_rate_to_egp(
            currency_code,
            rate_type=rate_type,
            as_of_date=as_of_date,
            bypass_cache=bypass_cache,
        )
        return float(rate_dec), eff_date, rate_id

    def convert_currency(
        self,
        amount: float,
        from_currency_code: str,
        to_currency_code: str = "EGP",
        rate_type: str = "commercial",
        as_of_date: Optional[date] = None,
    ):
        from modules.currencies.schemas import CurrencyConversionResponse

        if amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="المبلغ المراد تحويله يجب أن يكون أكبر من صفر.",
            )

        from_code = from_currency_code.upper().strip()
        to_code = to_currency_code.upper().strip()

        from_rate_egp, from_date, from_rate_id = self._get_rate_to_egp(from_code, rate_type=rate_type, as_of_date=as_of_date)
        to_rate_egp, _, _ = self._get_rate_to_egp(to_code, rate_type=rate_type, as_of_date=as_of_date)

        amount_dec = to_decimal(amount)
        from_rate_dec = to_decimal(from_rate_egp)
        to_rate_dec = to_decimal(to_rate_egp)
        base_egp_dec = amount_dec * from_rate_dec
        converted_dec = base_egp_dec / to_rate_dec
        applied_rate_dec = q_money(from_rate_dec / to_rate_dec, RATE_QUANTUM)
        converted_q = q_money(converted_dec, MONEY_QUANTUM)
        base_egp_q = q_money(base_egp_dec, MONEY_QUANTUM)

        rate_type_label = "البنك التجاري" if rate_type == "commercial" else "الجمارك الرسمي"
        summary_ar = (
            f"تم تحويل {amount_dec:,.2f} {from_code} إلى {converted_q:,.2f} {to_code} "
            f"بسعر صرف {_format_fx_rate(applied_rate_dec)} ({rate_type_label})"
        )

        return CurrencyConversionResponse(
            amount=amount,
            from_currency_code=from_code,
            to_currency_code=to_code,
            rate_type=rate_type,
            applied_rate=float(applied_rate_dec),
            converted_amount=float(converted_q),
            base_currency_equivalent_egp=float(base_egp_q),
            rate_date=from_date,
            exchange_rate_id=from_rate_id,
            summary_ar=summary_ar,
        )

    def calculate_gain_loss(
        self,
        foreign_amount: float,
        currency_code: str,
        initial_rate: float,
        settlement_rate: float,
        initial_date: Optional[date] = None,
        settlement_date: Optional[date] = None,
    ):
        from modules.currencies.schemas import ExchangeGainLossResponse

        if foreign_amount <= 0 or initial_rate <= 0 or settlement_rate <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="المبالغ وأسعار الصرف يجب أن تكون أكبر من صفر.",
            )

        code = currency_code.upper().strip()
        initial_egp = foreign_amount * initial_rate
        settlement_egp = foreign_amount * settlement_rate
        variance_egp = settlement_egp - initial_egp
        pct_change = ((settlement_rate - initial_rate) / initial_rate) * 100

        # For import liabilities: paying lower rate = GAIN (وفر), paying higher rate = LOSS (تكلفة أعلى)
        if variance_egp < 0:
            is_gain = True
            status_label = "ربح فروق عملة"
            summary_ar = f"انخفاض سعر الصرف حقق وفر / ربح فروق عملة بقيمة {abs(variance_egp):,.2f} جنيه مصري ({abs(pct_change):.2f}%-)"
        elif variance_egp > 0:
            is_gain = False
            status_label = "خسارة فروق عملة"
            summary_ar = f"ارتفاع سعر الصرف سبب زيادة تكلفة / خسارة فروق عملة بقيمة {variance_egp:,.2f} جنيه مصري ({pct_change:.2f}%+)"
        else:
            is_gain = False
            status_label = "تعادل"
            summary_ar = "تطابق سعر الربط مع سعر التسوية — لا توجد فروق أسعار عملات."

        return ExchangeGainLossResponse(
            foreign_amount=foreign_amount,
            currency_code=code,
            initial_rate=initial_rate,
            settlement_rate=settlement_rate,
            initial_amount_egp=round(initial_egp, 2),
            settlement_amount_egp=round(settlement_egp, 2),
            variance_egp=round(variance_egp, 2),
            is_gain=is_gain,
            status_label=status_label,
            percentage_change=round(pct_change, 2),
            summary_ar=summary_ar,
        )

    def get_rate_as_of(
        self,
        code: str,
        as_of_date: Optional[date] = None,
        rate_type: str = "customs",
    ):
        from modules.currencies.schemas import HistoricalRateResponse

        clean_code = code.strip().upper()
        if clean_code == "EGP":
            target_date = as_of_date or date.today()
            return HistoricalRateResponse(
                currency_code="EGP",
                currency_name="الجنيه المصري",
                rate_type=rate_type,
                rate=1.0,
                effective_date=target_date,
                as_of_date=target_date,
                rate_id=None,
                note_ar="العملة الأساسية (الجنيه المصري = 1.0000 ج.م)",
                note_en="Base currency (Egyptian Pound = 1.0000 EGP)",
            )

        currency = self.repo.get_currency_by_code(clean_code)
        if not currency:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"العملة '{clean_code}' غير موجودة بالنظام.",
            )

        target_date = as_of_date or date.today()
        rate_obj = self.repo.get_latest_rate(currency.currency_id, target_date=target_date)
        if not rate_obj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"لا يوجد سعر صرف مسجل للعملة '{clean_code}' حتى تاريخ {target_date}.",
            )

        is_customs = rate_type.lower() == "customs"
        raw_rate = rate_obj.customs_rate if is_customs else rate_obj.commercial_rate
        rate_dec = q_money(raw_rate, RATE_QUANTUM)
        rate_str = _format_fx_rate(rate_dec)
        rate_type_label = "الجمركي الرسمي" if is_customs else "التجاري بالبنك"
        rate_type_label_en = "Official customs" if is_customs else "Commercial bank"
        note_ar = f"السعر {rate_type_label} المعلن بتاريخ {rate_obj.effective_date}: 1 {clean_code} = {rate_str} ج.م"
        note_en = f"{rate_type_label_en} rate effective {rate_obj.effective_date}: 1 {clean_code} = {rate_str} EGP"

        return HistoricalRateResponse(
            currency_code=currency.currency_code,
            currency_name=currency.currency_name,
            rate_type=rate_type.lower(),
            rate=float(rate_dec),
            effective_date=rate_obj.effective_date,
            as_of_date=target_date,
            rate_id=rate_obj.rate_id,
            note_ar=note_ar,
            note_en=note_en,
        )

    # ─── Central Bank of Egypt (CBE) Live Sync & Excel Import ──────────────────

    def _apply_cbe_fetch_result(
        self,
        cbe_result,
        *,
        created_by: str,
        create_missing: bool = False,
        dry_run: bool = False,
        confirm_overwrite_manual: bool = False,
    ):
        from modules.currencies.schemas import CbePreviewRateItem, CbeSyncedRateItem, CbeSyncResponse
        from modules.integrations.cbe_client import get_currency_spec

        all_currencies = {
            c.currency_code.upper(): c
            for c in self.repo.get_all_currencies(include_inactive=True)
        }
        active_currencies = {
            code: c
            for code, c in all_currencies.items()
            if c.is_active and not c.is_base_currency
        }

        currencies_to_create: Dict[str, Tuple[str, str, int]] = {}
        batch_items: List[dict] = []
        synced_items: List[CbeSyncedRateItem] = []
        preview_items: List[CbePreviewRateItem] = []
        skipped_codes: List[str] = []
        inactive_codes: List[str] = []
        manual_conflict_codes: List[str] = []
        conflict_details: List[dict] = []

        for entry in cbe_result.entries:
            code = entry.currency_code.upper()
            sell_dec = _to_exact_decimal(entry.sell_rate)
            buy_dec = _to_exact_decimal(entry.buy_rate) if entry.buy_rate is not None else None
            curr = active_currencies.get(code)

            if curr is None:
                existing_any = all_currencies.get(code)
                if existing_any is not None:
                    # Base currency or soft-deleted currency: never attempt to re-create
                    # (avoids IntegrityError and keeps preview/apply identical).
                    if code not in skipped_codes:
                        skipped_codes.append(code)
                    if not existing_any.is_active and code not in inactive_codes:
                        inactive_codes.append(code)
                    preview_items.append(
                        CbePreviewRateItem(
                            currency_code=code,
                            currency_name=existing_any.currency_name,
                            effective_date=entry.effective_date,
                            old_commercial_rate=None,
                            new_commercial_rate=sell_dec,
                            old_customs_rate=None,
                            new_customs_rate=None,
                            buy_rate=buy_dec,
                            unit_divisor=entry.unit_divisor,
                            existing_created_by=None,
                            is_manual_override_required=False,
                            action="skip",
                        )
                    )
                    continue

                if create_missing:
                    _, name, symbol, decimals, _ = get_currency_spec(code)
                    currencies_to_create[code] = (name, symbol, decimals)
                    preview_items.append(
                        CbePreviewRateItem(
                            currency_code=code,
                            currency_name=name,
                            effective_date=entry.effective_date,
                            old_commercial_rate=None,
                            new_commercial_rate=sell_dec,
                            old_customs_rate=None,
                            new_customs_rate=sell_dec,
                            buy_rate=buy_dec,
                            unit_divisor=entry.unit_divisor,
                            existing_created_by=None,
                            is_manual_override_required=False,
                            action="insert",
                        )
                    )
                    if not dry_run:
                        batch_items.append(
                            {
                                "currency_code_new": code,
                                "currency_id": None,
                                "commercial_rate": sell_dec,
                                "customs_rate": sell_dec,
                                "effective_date": entry.effective_date,
                                "created_by": created_by,
                            }
                        )
                        synced_items.append(
                            CbeSyncedRateItem(
                                currency_code=code,
                                currency_name=name,
                                sell_rate=sell_dec,
                                buy_rate=buy_dec,
                                previous_commercial_rate=None,
                                previous_customs_rate=None,
                                effective_date=entry.effective_date,
                                unit_divisor=entry.unit_divisor,
                                existing_created_by=None,
                                is_manual_override_required=False,
                                action="insert",
                            )
                        )
                    continue

                if code not in skipped_codes:
                    skipped_codes.append(code)
                _, default_name, _, _, _ = get_currency_spec(code)
                preview_items.append(
                    CbePreviewRateItem(
                        currency_code=code,
                        currency_name=default_name,
                        effective_date=entry.effective_date,
                        old_commercial_rate=None,
                        new_commercial_rate=sell_dec,
                        old_customs_rate=None,
                        new_customs_rate=None,
                        buy_rate=buy_dec,
                        unit_divisor=entry.unit_divisor,
                        existing_created_by=None,
                        is_manual_override_required=False,
                        action="skip",
                    )
                )
                continue

            same_day_rows = self.repo.get_active_rates_on_date_exact(curr.currency_id, entry.effective_date)
            primary_same_day = same_day_rows[0] if same_day_rows else None
            prev = primary_same_day or self.repo.get_latest_rate_exact(curr.currency_id, target_date=entry.effective_date)

            old_comm = prev.commercial_rate if prev is not None else None
            old_cust = prev.customs_rate if prev is not None else None

            # Preserve an existing official customs_rate; CBE sell sync updates commercial_rate only (M5).
            new_cust = old_cust if old_cust is not None else sell_dec

            # Check ALL active rows on (currency_id, effective_date), not just the newest row.
            manual_rows = [r for r in same_day_rows if is_manual_exchange_rate(r.rate)]
            conflicting_manual_rows = [r for r in manual_rows if r.commercial_rate != sell_dec]
            has_manual_same_day = bool(manual_rows)
            has_manual_conflict = bool(conflicting_manual_rows)

            if conflicting_manual_rows:
                existing_actor = conflicting_manual_rows[0].rate.created_by
                report_old_comm = conflicting_manual_rows[0].commercial_rate
            elif manual_rows:
                existing_actor = manual_rows[0].rate.created_by
                report_old_comm = manual_rows[0].commercial_rate
            else:
                existing_actor = primary_same_day.rate.created_by if primary_same_day is not None else None
                report_old_comm = old_comm

            rate_changed = (
                primary_same_day is None
                or primary_same_day.commercial_rate != sell_dec
                or has_manual_conflict
            )

            if primary_same_day is None:
                action = "insert"
                override_required = False
            elif (has_manual_conflict or (has_manual_same_day and rate_changed)) and not confirm_overwrite_manual:
                action = "conflict"
                override_required = True
                if code not in manual_conflict_codes:
                    manual_conflict_codes.append(code)
                conflict_details.append(
                    {
                        "currency_code": curr.currency_code,
                        "effective_date": entry.effective_date.isoformat(),
                        "existing_created_by": existing_actor,
                        "old_commercial_rate": str(report_old_comm) if report_old_comm is not None else None,
                        "new_commercial_rate": str(sell_dec),
                        "old_customs_rate": str(old_cust) if old_cust is not None else None,
                        "new_customs_rate": str(new_cust),
                    }
                )
            elif not rate_changed:
                action = "skip"
                override_required = False
            else:
                action = "update"
                override_required = has_manual_same_day

            preview_items.append(
                CbePreviewRateItem(
                    currency_code=curr.currency_code,
                    currency_name=curr.currency_name,
                    effective_date=entry.effective_date,
                    old_commercial_rate=report_old_comm,
                    new_commercial_rate=sell_dec,
                    old_customs_rate=old_cust,
                    new_customs_rate=new_cust,
                    buy_rate=buy_dec,
                    unit_divisor=entry.unit_divisor,
                    existing_created_by=existing_actor,
                    is_manual_override_required=override_required,
                    action=action,
                )
            )

            # Skip unchanged rows for BOTH manual and non-manual rates: no DB write,
            # no version bump, no duplicate row, and do NOT count toward synced_count.
            if action == "skip":
                if curr.currency_code not in skipped_codes:
                    skipped_codes.append(curr.currency_code)
                continue

            if action == "conflict":
                continue

            batch_items.append(
                {
                    "currency_id": curr.currency_id,
                    "commercial_rate": sell_dec,
                    "customs_rate": new_cust,
                    "effective_date": entry.effective_date,
                    "created_by": created_by,
                }
            )
            synced_items.append(
                CbeSyncedRateItem(
                    currency_code=curr.currency_code,
                    currency_name=curr.currency_name,
                    sell_rate=sell_dec,
                    buy_rate=buy_dec,
                    previous_commercial_rate=report_old_comm,
                    previous_customs_rate=old_cust,
                    effective_date=entry.effective_date,
                    unit_divisor=entry.unit_divisor,
                    existing_created_by=existing_actor,
                    is_manual_override_required=override_required,
                    action=action,
                )
            )

        if dry_run:
            conflict_note = (
                f" (يوجد {len(manual_conflict_codes)} سعر يدوي يتطلب تأكيد الاستبدال: {', '.join(manual_conflict_codes)})"
                if manual_conflict_codes
                else ""
            )
            return CbeSyncResponse(
                status="PREVIEW",
                source=cbe_result.source,
                rate_basis="SELL",
                effective_date=cbe_result.effective_date,
                synced_count=0,
                dry_run=True,
                has_manual_conflicts=bool(manual_conflict_codes),
                skipped_codes=skipped_codes,
                manual_conflict_codes=manual_conflict_codes,
                rates=[],
                preview=preview_items,
                message=f"معاينة استيراد أسعار البنك المركزي بدون حفظ في قاعدة البيانات{conflict_note}.",
            )

        if manual_conflict_codes and not confirm_overwrite_manual:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CBE_MANUAL_RATE_CONFLICT",
                    "message": (
                        f"يوجد أسعار صرف مُدخلة يدوياً لنفس التاريخ للعملات: {', '.join(manual_conflict_codes)}. "
                        "يرجى مراجعة المعاينة وتأكيد الاستبدال صراحةً من نافذة المعاينة قبل الاعتماد."
                    ),
                    "manual_conflict_codes": manual_conflict_codes,
                    "conflicts": conflict_details,
                },
            )

        # Create missing currencies and upsert rates in a SINGLE atomic transaction.
        # On any failure, roll back so zero orphan currencies remain.
        if batch_items:
            try:
                for item in batch_items:
                    new_code = item.pop("currency_code_new", None)
                    if new_code is not None:
                        curr = active_currencies.get(new_code)
                        if curr is None:
                            name, symbol, decimals = currencies_to_create[new_code]
                            curr = self.repo.create_currency(
                                CurrencyCreate(
                                    currency_code=new_code,
                                    currency_name=name,
                                    currency_symbol=symbol,
                                    is_base_currency=False,
                                    decimal_places=decimals,
                                ),
                                commit=False,
                            )
                            active_currencies[new_code] = curr
                        item["currency_id"] = curr.currency_id

                self.repo.upsert_exchange_rates_batch(batch_items, commit=False)
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            clear_currency_cache()

        action_label = "مزامنة" if cbe_result.source == "CBE_LIVE" else "استيراد"
        inactive_note = (
            f" (تم تخطي عملات غير نشطة: {', '.join(inactive_codes)})"
            if inactive_codes
            else ""
        )
        if synced_items:
            message = f"تم {action_label} {len(synced_items)} سعر صرف (سعر البيع) من البنك المركزي المصري بنجاح{inactive_note}."
        elif skipped_codes:
            message = f"لا توجد تغييرات لحفظها؛ تم تخطي {len(skipped_codes)} عملة{inactive_note}."
        else:
            message = "لم يتم العثور على عملات نشطة مطابقة في النظام لتحديثها."

        return CbeSyncResponse(
            status="SUCCESS",
            source=cbe_result.source,
            rate_basis="SELL",
            effective_date=cbe_result.effective_date,
            synced_count=len(synced_items),
            dry_run=False,
            has_manual_conflicts=False,
            skipped_codes=skipped_codes,
            manual_conflict_codes=[],
            rates=synced_items,
            preview=preview_items,
            message=message,
        )

    def sync_from_cbe(
        self,
        create_missing: bool = False,
        dry_run: bool = False,
        confirm_overwrite_manual: bool = False,
    ):
        from modules.integrations.cbe_client import CbeFetchError, fetch_live_rates

        try:
            cbe_result = fetch_live_rates()
        except CbeFetchError as exc:
            err_code = getattr(exc, "code", None)
            detail = {"code": err_code, "message": str(exc)} if err_code else str(exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=detail,
            ) from exc

        return self._apply_cbe_fetch_result(
            cbe_result,
            created_by="CBE_AUTO_SYNC",
            create_missing=create_missing,
            dry_run=dry_run,
            confirm_overwrite_manual=confirm_overwrite_manual,
        )

    def import_cbe_excel(
        self,
        file_bytes: bytes,
        filename: str = "",
        create_missing: bool = False,
        dry_run: bool = False,
        confirm_overwrite_manual: bool = False,
    ):
        from modules.integrations.cbe_client import CbeFetchError, parse_cbe_excel

        try:
            cbe_result = parse_cbe_excel(file_bytes, filename=filename)
        except CbeFetchError as exc:
            err_code = getattr(exc, "code", None)
            detail = {"code": err_code, "message": str(exc)} if err_code else str(exc)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=detail,
            ) from exc

        return self._apply_cbe_fetch_result(
            cbe_result,
            created_by="CBE_EXCEL_IMPORT",
            create_missing=create_missing,
            dry_run=dry_run,
            confirm_overwrite_manual=confirm_overwrite_manual,
        )
