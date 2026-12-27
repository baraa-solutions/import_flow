import re
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.common.name_normalizer import check_duplicate_name
from .model import Supplier
from .repository import foreign_exporter_id_exists
from .schemas import SupplierCreate

_NAME_STOPWORDS = {
    "co", "ltd", "limited", "inc", "corp", "corporation", "llc", "spa", "gmbh", "company", "group", "factory",
    "trade", "trading", "international", "holding", "holdings", "industries", "industrial",
    "شركة", "مؤسسة", "مصنع", "مجموعة", "محدودة", "ذمم", "ذ", "م", "تجارية", "صناعية", "استيراد", "تصدير",
}


def _candidate_name_filters(name: str):
    """Builds conservative SQL LIKE filters from significant tokens so stopwords don't hide duplicates."""
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", (name or "").lower().strip())
    words = [w for w in text.split() if len(w) >= 2]
    significant = [w for w in words if w not in _NAME_STOPWORDS]
    tokens: list[str] = []
    if significant:
        tokens.append(significant[0][:4])
        if len(significant) >= 2:
            tokens.append(significant[1][:4])
    elif words:
        tokens.append(words[0][:4])

    if words and words[0] not in _NAME_STOPWORDS and len(words[0]) >= 3:
        raw_prefix = text[:4].strip()
        if len(raw_prefix) >= 3:
            tokens.append(raw_prefix)

    seen: set[str] = set()
    filters = []
    for tok in tokens:
        escaped = tok.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{escaped}%"
        if pat not in seen:
            seen.add(pat)
            filters.append(Supplier.company_name.ilike(pat, escape="\\"))
    if not filters:
        filters.append(func.lower(Supplier.company_name) == (name or "").strip().lower())
    return filters


def validate_supplier(
    db: Session,
    supplier: SupplierCreate
) -> None:
    # 1. Company Name Required
    if not supplier.company_name or not supplier.company_name.strip():
        raise HTTPException(
            status_code=400,
            detail="اسم الشركة / المورد الأجنبي مطلوب."
        )

    # 2. Strict Duplicate Name Detection (Active & Inactive Suppliers) via filtered SQL candidates
    candidate_rows = (
        db.query(Supplier.company_name, Supplier.supplier_code)
        .filter(or_(*_candidate_name_filters(supplier.company_name)))
        .all()
    )
    existing_names = [row[0] for row in candidate_rows if row[0]]
    matched_name = check_duplicate_name(supplier.company_name, existing_names)

    if matched_name:
        matched_code = next((row[1] for row in candidate_rows if row[0] == matched_name), None)
        code_info = f" (كود المورد: {matched_code})" if matched_code else ""
        raise HTTPException(
            status_code=400,
            detail=f"عفواً! المورد الأجنبي '{supplier.company_name.strip()}' مسجل بالفعل بالنظام من قبل باسم متطابق أو تشابه كبير: '{matched_name}'{code_info}. لا يمكن تكرار تسجيل الموردين."
        )

    # 3. Duplicate Exporter ID check via optimized SQL EXISTS query
    exp_id = (supplier.foreign_exporter_id or "").strip()
    if exp_id and not exp_id.startswith("EXP-SUP-"):
        if foreign_exporter_id_exists(db, exp_id):
            raise HTTPException(
                status_code=400,
                detail=f"عفواً! رقم السجل / المعرف الضريبي للمورد الأجنبي '{exp_id}' مسجل بالفعل بالنظام لمورد آخر."
            )


# ==================================================
# Sub-Ledger & Credit Limit Governance (Trello GzFff0Pc)
# ==================================================

SUPPLIER_CREDIT_LIMIT_EXCEEDED = "SUPPLIER_CREDIT_LIMIT_EXCEEDED"
SUPPLIER_CREDIT_OVERRIDE_FORBIDDEN = "SUPPLIER_CREDIT_OVERRIDE_FORBIDDEN"
SUPPLIER_CREDIT_LIMIT_INVALID = "SUPPLIER_CREDIT_LIMIT_INVALID"
CREDIT_LIMIT_POLICIES = ("WARN", "BLOCK")


def supplier_coded_error(status_code: int, code: str, message_ar: str, **params) -> HTTPException:
    """HTTP error with a machine code + params next to the Arabic message (same shape as the FOB engine)."""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message_ar, **params})


def validate_credit_limit_settings(db: Session, credit_limit: float, currency, policy) -> tuple:
    """Returns (currency_code or None, policy_code). Limit >= 0 (0 = no limit), registered active currency,
    policy WARN or BLOCK."""
    from modules.currencies.model import Currency

    if credit_limit is None or float(credit_limit) < 0:
        raise supplier_coded_error(422, SUPPLIER_CREDIT_LIMIT_INVALID, "الحد الائتماني لا يجوز أن يكون سالباً.",
                                   field="credit_limit")
    policy_code = (policy or "BLOCK").strip().upper()
    if policy_code not in CREDIT_LIMIT_POLICIES:
        raise supplier_coded_error(422, SUPPLIER_CREDIT_LIMIT_INVALID,
                                   "سياسة الحد الائتماني يجب أن تكون WARN أو BLOCK.", field="credit_limit_policy")
    currency_code = (currency or "").strip().upper() or None
    if currency_code and currency_code != "EGP":
        exists = (
            db.query(Currency)
            .filter(Currency.currency_code == currency_code, Currency.is_active == True)  # noqa: E712
            .first()
        )
        if exists is None:
            raise supplier_coded_error(422, SUPPLIER_CREDIT_LIMIT_INVALID,
                                       f"عملة الحد الائتماني '{currency_code}' غير مسجلة أو غير نشطة.",
                                       field="credit_limit_currency")
    return currency_code, policy_code
