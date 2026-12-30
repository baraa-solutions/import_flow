from datetime import date
from modules.common.audit_stamp import SYSTEM_ACTOR, resolve_actor, set_created_info
from typing import List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.clock import cairo_today
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import CurrencyCreate, CurrencyUpdate, ExchangeRateCreate


class CurrencyRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_currency_by_id(self, currency_id: int) -> Optional[Currency]:
        return self.db.query(Currency).filter(Currency.currency_id == currency_id).first()

    def get_currency_by_code(self, currency_code: str) -> Optional[Currency]:
        return (
            self.db.query(Currency)
            .filter(Currency.currency_code == currency_code.upper().strip())
            .first()
        )

    def get_all_currencies(self, include_inactive: bool = False, search: Optional[str] = None) -> List[Currency]:
        query = self.db.query(Currency)

        if not include_inactive:
            query = query.filter(Currency.is_active.is_(True))

        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Currency.currency_code.ilike(pattern),
                    Currency.currency_name.ilike(pattern),
                )
            )

        return query.order_by(Currency.is_base_currency.desc(), Currency.currency_code.asc()).all()

    def create_currency(self, data: CurrencyCreate, actor: str = SYSTEM_ACTOR) -> Currency:
        currency = Currency(
            currency_code=data.currency_code.upper().strip(),
            currency_name=data.currency_name.strip(),
            currency_symbol=data.currency_symbol.strip(),
            is_base_currency=data.is_base_currency,
            decimal_places=data.decimal_places,
            is_active=True,
        )
        set_created_info(currency, actor)
        self.db.add(currency)
        self.db.commit()
        self.db.refresh(currency)
        return currency

    def update_currency(self, currency: Currency, data: CurrencyUpdate) -> Currency:
        update_data = data.model_dump(exclude_unset=True)
        update_data.pop("version", None)
        for field, value in update_data.items():
            if value is not None and isinstance(value, str):
                value = value.strip()
            setattr(currency, field, value)

        self.db.commit()
        self.db.refresh(currency)
        return currency

    def soft_delete_currency(self, currency: Currency) -> Currency:
        currency.is_active = False
        self.db.commit()
        self.db.refresh(currency)
        return currency

    def restore_currency(self, currency: Currency) -> Currency:
        currency.is_active = True
        self.db.commit()
        self.db.refresh(currency)
        return currency

    # Exchange Rates
    def add_exchange_rate(
        self,
        data: ExchangeRateCreate,
        bump_replaced_version: bool = True,
        actor: str = SYSTEM_ACTOR,
    ) -> ExchangeRate:
        if data.replace:
            updates = {"is_active": False}
            if bump_replaced_version:
                updates["version"] = ExchangeRate.version + 1
            (
                self.db.query(ExchangeRate)
                .filter(
                    ExchangeRate.currency_id == data.currency_id,
                    ExchangeRate.effective_date == data.effective_date,
                    ExchangeRate.is_active.is_(True),
                )
                .update(updates, synchronize_session=False)
            )
        rate = ExchangeRate(
            currency_id=data.currency_id,
            commercial_rate=data.commercial_rate,
            customs_rate=data.customs_rate,
            effective_date=data.effective_date,
            created_by=resolve_actor(actor),
            is_active=True,
        )
        self.db.add(rate)
        self.db.commit()
        self.db.refresh(rate)
        return rate

    def get_rate_by_id(self, rate_id: int) -> Optional[ExchangeRate]:
        return self.db.query(ExchangeRate).filter(ExchangeRate.rate_id == rate_id).first()

    def get_active_rate_on_date(self, currency_id: int, effective_date: date) -> Optional[ExchangeRate]:
        return (
            self.db.query(ExchangeRate)
            .filter(
                ExchangeRate.currency_id == currency_id,
                ExchangeRate.effective_date == effective_date,
                ExchangeRate.is_active.is_(True),
            )
            .order_by(ExchangeRate.created_at.desc(), ExchangeRate.rate_id.desc())
            .first()
        )

    def get_latest_rate(self, currency_id: int, target_date: Optional[date] = None) -> Optional[ExchangeRate]:
        query = self.db.query(ExchangeRate).filter(
            ExchangeRate.currency_id == currency_id,
            ExchangeRate.is_active.is_(True),
        )
        ref_date = target_date or cairo_today()
        query = query.filter(ExchangeRate.effective_date <= ref_date)

        return query.order_by(ExchangeRate.effective_date.desc(), ExchangeRate.created_at.desc()).first()

    def get_rates_history(self, currency_id: int) -> List[ExchangeRate]:
        return (
            self.db.query(ExchangeRate)
            .filter(ExchangeRate.currency_id == currency_id)
            .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.created_at.desc())
            .all()
        )

    def upsert_exchange_rates_batch(self, items: List[dict]) -> List[ExchangeRate]:
        """
        Atomically inserts exchange rates, replacing any active rows for the same
        (currency_id, effective_date). Each item dict contains:
        currency_id, commercial_rate, customs_rate, effective_date, created_by.

        Precision note: rates are passed straight through without Python rounding
        or truncation. ExchangeRate.commercial_rate / customs_rate are declared as
        Numeric(12, 4); SQLite stores the unrounded value as REAL while SQLAlchemy's
        SQLite Numeric processor rounds ORM reads to 4 decimal places.
        """
        if not items:
            return []

        created_rows: List[ExchangeRate] = []
        for item in items:
            (
                self.db.query(ExchangeRate)
                .filter(
                    ExchangeRate.currency_id == item["currency_id"],
                    ExchangeRate.effective_date == item["effective_date"],
                    ExchangeRate.is_active.is_(True),
                )
                .update(
                    {"is_active": False, "version": ExchangeRate.version + 1},
                    synchronize_session=False,
                )
            )
            row = ExchangeRate(
                currency_id=item["currency_id"],
                commercial_rate=item["commercial_rate"],
                customs_rate=item["customs_rate"],
                effective_date=item["effective_date"],
                created_by=item.get("created_by") or "CBE_SYNC",
                is_active=True,
            )
            self.db.add(row)
            created_rows.append(row)

        self.db.commit()
        for row in created_rows:
            self.db.refresh(row)
        return created_rows
