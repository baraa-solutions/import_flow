"""
Third-Party Payment Authorization Service (Batch 2 Stage 4 / PR-2D / D21).

Rules:
- Payments marked ``is_third_party_payment=True`` (or detected as mismatched against a linked Supplier's
  non-null bank details / beneficiary name during SWIFT reconciliation) require an APPROVED, active,
  non-expired ``PaymentThirdPartyAuthorization`` linked to that ``payment_id`` with a matching third-party name.
- Written authorization document uploads use strict extension allow-list, bounded read (in router),
  magic-byte verification (in router), sanitised filename, and path containment under
  ``uploads/third_party_authorizations/{auth_id}``. Existing documents are retained on disk for auditability.
- Strict Segregation of Duties (NO admin bypass): the approver must not match ``recorded_by``,
  ``authorization_doc_uploaded_by``, or ``created_by`` (casefolded). DB CHECK also enforces
  ``approved_by IS NULL OR approved_by <> recorded_by``.
- ``AuditLogService.log_activity()`` is always called AFTER the database commit.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

from fastapi import status
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common import system_messages as sm
from modules.common.clock import cairo_today
from modules.common.concurrency import begin_write_tx, cas_update
from modules.common.safe_paths import resolve_inside, resolve_safe_path, sanitize_filename
from modules.common.sequence_generator import next_yearly_code
from modules.common.validators import not_found, require_active
from modules.financial_approval.model import PaymentRequestSession, PaymentThirdPartyAuthorization
from modules.financial_approval.schemas import (
    ThirdPartyAuthApproveRequest,
    ThirdPartyAuthCreate,
    ThirdPartyAuthRejectRequest,
    ThirdPartyAuthRevokeRequest,
    ThirdPartyAuthUpdate,
)
from modules.financial_approval.validators import PAYMENT_PAID, fa_error, resolve_actor
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier
from utils.db_safety import app_base_dir

logger = logging.getLogger(__name__)

AUTH_PENDING = "PENDING"
AUTH_APPROVED = "APPROVED"
AUTH_REJECTED = "REJECTED"
AUTH_REVOKED = "REVOKED"
AUTH_STATUSES: FrozenSet[str] = frozenset({AUTH_PENDING, AUTH_APPROVED, AUTH_REJECTED, AUTH_REVOKED})

THIRD_PARTY_AUTH_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".png", ".jpg", ".jpeg"})

_L_AUTH = "تفويض الدفع لطرف ثالث"
_L_PAYMENT = "طلب الصرف"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _upload_root() -> Path:
    return app_base_dir() / "uploads" / "third_party_authorizations"


def _tpa_error(status_code: int, code: str, **params: Any):
    return fa_error(status_code, code, sm.render_en(code, params, "note"), **params)


def normalize_party_name(value: Optional[str]) -> str:
    """Casefolded alphanumeric normalization preserving Latin and Arabic letters."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", str(value).casefold())


def party_names_match(a: Optional[str], b: Optional[str]) -> bool:
    """Exact normalized match for enforcing authorized third-party beneficiary equality."""
    na = normalize_party_name(a)
    nb = normalize_party_name(b)
    return bool(na and nb and na == nb)


_LEGAL_SUFFIXES = frozenset({
    "co", "company", "ltd", "limited", "llc", "inc", "incorporated",
    "corp", "corporation", "gmbh", "ag", "sa", "spa", "bv", "nv", "and",
})


def _party_core_tokens(value: Optional[str]) -> str:
    """Normalize a party name and strip common legal suffixes for mismatch screening."""
    if not value:
        return ""
    tokens = [t for t in re.split(r"[^a-z0-9\u0600-\u06ff]+", str(value).casefold()) if t]
    core = [t for t in tokens if t not in _LEGAL_SUFFIXES]
    return "".join(core or tokens)


def _is_cross_script_name_pair(a: Optional[str], b: Optional[str]) -> bool:
    """Return True when one name uses Arabic script and the other uses ASCII Latin only."""
    sa, sb = str(a or ""), str(b or "")
    a_ar = bool(re.search(r"[\u0600-\u06ff]", sa))
    b_ar = bool(re.search(r"[\u0600-\u06ff]", sb))
    a_lat = bool(re.search(r"[a-zA-Z]", sa))
    b_lat = bool(re.search(r"[a-zA-Z]", sb))
    return (a_ar and not a_lat and b_lat and not b_ar) or (b_ar and not b_lat and a_lat and not a_ar)


def _normalize_iban(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"[\s\-]+", "", str(value)).upper()


def _normalize_swift(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", "", str(value)).upper()


def _snapshot(item: PaymentThirdPartyAuthorization) -> Dict[str, Any]:
    return {
        "auth_id": item.auth_id,
        "auth_code": item.auth_code,
        "payment_id": item.payment_id,
        "import_file_id": item.import_file_id,
        "supplier_id": item.supplier_id,
        "third_party_name": item.third_party_name,
        "third_party_country": item.third_party_country,
        "third_party_iban": item.third_party_iban,
        "third_party_swift_code": item.third_party_swift_code,
        "third_party_bank_name": item.third_party_bank_name,
        "relationship_to_supplier": item.relationship_to_supplier,
        "reason": item.reason,
        "authorization_doc_path": item.authorization_doc_path,
        "authorization_doc_uploaded_by": item.authorization_doc_uploaded_by,
        "valid_from": item.valid_from.isoformat() if item.valid_from else None,
        "valid_until": item.valid_until.isoformat() if item.valid_until else None,
        "status": item.status,
        "recorded_by": item.recorded_by,
        "recorded_at": item.recorded_at.isoformat() if item.recorded_at else None,
        "approved_by": item.approved_by,
        "approved_at": item.approved_at.isoformat() if item.approved_at else None,
        "rejection_reason": item.rejection_reason,
        "version": item.version,
        "is_active": bool(item.is_active),
        "created_by": item.created_by,
        "updated_by": item.updated_by,
    }


def _audit(
    db: Session,
    *,
    entity_id: int,
    entity_code: str,
    action: str,
    actor: str,
    old_data: Optional[Dict[str, Any]] = None,
    new_data: Optional[Dict[str, Any]] = None,
    summary: Optional[str] = None,
) -> None:
    AuditLogService(db).log_activity(
        entity_type="PaymentThirdPartyAuthorization",
        entity_id=entity_id,
        entity_code=entity_code,
        action=action,
        performed_by=actor,
        old_data=old_data,
        new_data=new_data,
        changes_summary=summary,
    )


def _get_auth(db: Session, auth_id: int) -> PaymentThirdPartyAuthorization:
    row = (
        db.query(PaymentThirdPartyAuthorization)
        .filter(
            PaymentThirdPartyAuthorization.auth_id == auth_id,
            PaymentThirdPartyAuthorization.is_active == True,
        )
        .first()
    )
    if row is None:
        raise not_found(_L_AUTH, auth_id)
    return row


def _validate_date_range(valid_from: Optional[date], valid_until: Optional[date]) -> None:
    if valid_from is not None and valid_until is not None and valid_until < valid_from:
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DATE_RANGE_INVALID")


def _validate_doc_on_disk(auth: PaymentThirdPartyAuthorization) -> str:
    raw = (auth.authorization_doc_path or "").strip()
    if not raw:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_DOC_REQUIRED",
            auth_code=auth.auth_code,
        )
    root = _upload_root()
    auth_dir = (root / str(auth.auth_id)).resolve()
    try:
        resolved = resolve_inside(root, raw)
    except ValueError as exc:
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID") from exc
    if not resolved.is_relative_to(auth_dir):
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID")
    if resolved.suffix.lower() not in THIRD_PARTY_AUTH_EXTENSIONS:
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID")
    if not resolved.is_file():
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID")
    return resolved.relative_to(root.resolve()).as_posix()


def _raise_locked_conflict(row: PaymentThirdPartyAuthorization) -> None:
    if not row.is_active:
        raise not_found(_L_AUTH, row.auth_id)
    raise _tpa_error(
        status.HTTP_409_CONFLICT,
        "FA_THIRD_PARTY_AUTH_LOCKED",
        auth_code=row.auth_code,
        status=row.status,
    )


def detect_third_party_mismatch(
    db: Session,
    payment: PaymentRequestSession,
    *,
    beneficiary_name: Optional[str] = None,
    iban_account_no: Optional[str] = None,
    swift_code: Optional[str] = None,
) -> Dict[str, Any]:
    """Compare incoming/payment beneficiary details against non-null fields on the linked Supplier.

    NULL/unpopulated Supplier bank fields never trigger a false positive so legacy rows and existing
    tests without Supplier banking metadata stay unaffected.
    """
    reasons: List[str] = []
    if not payment.supplier_id:
        return {"is_mismatch": False, "reasons": reasons}

    supplier = db.query(Supplier).filter(Supplier.supplier_id == payment.supplier_id).first()
    if supplier is None:
        return {"is_mismatch": False, "reasons": reasons}

    sup_iban = _normalize_iban(supplier.iban)
    inc_iban = _normalize_iban(iban_account_no)
    if sup_iban and inc_iban and sup_iban != inc_iban:
        reasons.append("IBAN_MISMATCH")

    sup_swift = _normalize_swift(supplier.swift_code)
    inc_swift = _normalize_swift(swift_code)
    if sup_swift and inc_swift:
        sup_bic = sup_swift[:8] if len(sup_swift) >= 8 else sup_swift
        inc_bic = inc_swift[:8] if len(inc_swift) >= 8 else inc_swift
        if sup_bic != inc_bic:
            reasons.append("SWIFT_CODE_MISMATCH")

    sup_name = _party_core_tokens(supplier.company_name)
    inc_name = _party_core_tokens(beneficiary_name)
    if (
        sup_name
        and inc_name
        and not _is_cross_script_name_pair(supplier.company_name, beneficiary_name)
        and not (sup_name in inc_name or inc_name in sup_name)
    ):
        reasons.append("BENEFICIARY_NAME_MISMATCH")

    return {"is_mismatch": bool(reasons), "reasons": reasons}


def require_valid_third_party_authorization(
    db: Session,
    payment: PaymentRequestSession,
    *,
    incoming_beneficiary_name: Optional[str] = None,
    check_swift_mismatch: bool = False,
    incoming_iban: Optional[str] = None,
    incoming_swift: Optional[str] = None,
) -> Optional[PaymentThirdPartyAuthorization]:
    """Block approval / execution / reconciliation when third-party payment lacks valid authorization."""
    mismatch_info = {"is_mismatch": False, "reasons": []}
    if check_swift_mismatch:
        mismatch_info = detect_third_party_mismatch(
            db,
            payment,
            beneficiary_name=incoming_beneficiary_name,
            iban_account_no=incoming_iban,
            swift_code=incoming_swift,
        )

    requires_auth = bool(payment.is_third_party_payment) or bool(mismatch_info["is_mismatch"])
    if not requires_auth:
        return None

    if not payment.third_party_auth_id:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_AUTH_REQUIRED",
            payment_code=payment.payment_code,
        )

    auth = (
        db.query(PaymentThirdPartyAuthorization)
        .filter(
            PaymentThirdPartyAuthorization.auth_id == payment.third_party_auth_id,
            PaymentThirdPartyAuthorization.is_active == True,
        )
        .first()
    )
    if auth is None or auth.payment_id != payment.payment_id or auth.status != AUTH_APPROVED:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_AUTH_REQUIRED",
            payment_code=payment.payment_code,
        )

    today = cairo_today()
    if auth.valid_from is not None and today < auth.valid_from:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_AUTH_EXPIRED",
            auth_code=auth.auth_code,
        )
    if auth.valid_until is not None and today > auth.valid_until:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_AUTH_EXPIRED",
            auth_code=auth.auth_code,
        )

    _validate_doc_on_disk(auth)

    expected_beneficiary = (
        (incoming_beneficiary_name or "").strip()
        or (payment.third_party_beneficiary_name or "").strip()
        or (payment.beneficiary_name or "").strip()
    )
    if expected_beneficiary and not party_names_match(auth.third_party_name, expected_beneficiary):
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_NAME_MISMATCH",
            beneficiary_name=expected_beneficiary,
            third_party_name=auth.third_party_name,
            auth_code=auth.auth_code,
        )

    auth_iban = _normalize_iban(auth.third_party_iban)
    inc_iban = _normalize_iban(incoming_iban)
    if auth_iban and inc_iban and auth_iban != inc_iban:
        raise _tpa_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "FA_THIRD_PARTY_NAME_MISMATCH",
            beneficiary_name=f"{expected_beneficiary or auth.third_party_name} ({inc_iban})",
            third_party_name=f"{auth.third_party_name} ({auth_iban})",
            auth_code=auth.auth_code,
        )

    auth_swift = _normalize_swift(auth.third_party_swift_code)
    inc_swift = _normalize_swift(incoming_swift)
    if auth_swift and inc_swift:
        auth_bic = auth_swift[:8] if len(auth_swift) >= 8 else auth_swift
        inc_bic = inc_swift[:8] if len(inc_swift) >= 8 else inc_swift
        if auth_bic != inc_bic:
            raise _tpa_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FA_THIRD_PARTY_NAME_MISMATCH",
                beneficiary_name=f"{expected_beneficiary or auth.third_party_name} ({inc_bic})",
                third_party_name=f"{auth.third_party_name} ({auth_bic})",
                auth_code=auth.auth_code,
            )

    return auth


def list_third_party_authorizations_service(
    db: Session,
    *,
    payment_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    include_inactive: bool = False,
) -> List[PaymentThirdPartyAuthorization]:
    q = db.query(PaymentThirdPartyAuthorization)
    if not include_inactive:
        q = q.filter(PaymentThirdPartyAuthorization.is_active == True)
    if payment_id is not None:
        q = q.filter(PaymentThirdPartyAuthorization.payment_id == payment_id)
    if supplier_id is not None:
        q = q.filter(PaymentThirdPartyAuthorization.supplier_id == supplier_id)
    if status_filter:
        q = q.filter(PaymentThirdPartyAuthorization.status == status_filter.strip().upper())
    return q.order_by(PaymentThirdPartyAuthorization.auth_id.desc()).all()


def get_third_party_authorization_service(db: Session, auth_id: int) -> PaymentThirdPartyAuthorization:
    return _get_auth(db, auth_id)


def create_third_party_authorization_service(
    db: Session,
    payload: ThirdPartyAuthCreate,
    *,
    actor: str,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    _validate_date_range(payload.valid_from, payload.valid_until)

    begin_write_tx(db)
    try:
        payment = require_active(
            db,
            PaymentRequestSession,
            payload.payment_id,
            _L_PAYMENT,
            status_code=status.HTTP_404_NOT_FOUND,
        )
        import_file_id = payload.import_file_id if payload.import_file_id is not None else payment.import_file_id
        supplier_id = payload.supplier_id if payload.supplier_id is not None else payment.supplier_id
        if import_file_id is not None:
            require_active(db, ImportFile, import_file_id, "ملف الاستيراد", status_code=status.HTTP_404_NOT_FOUND)
        if supplier_id is not None:
            require_active(db, Supplier, supplier_id, "المورد", status_code=status.HTTP_404_NOT_FOUND)

        now = _now()
        auth_code = next_yearly_code(db, PaymentThirdPartyAuthorization.auth_code, "TPA", pad=3, acquire_lock=False)
        row = PaymentThirdPartyAuthorization(
            auth_code=auth_code,
            payment_id=payment.payment_id,
            import_file_id=import_file_id,
            supplier_id=supplier_id,
            third_party_name=payload.third_party_name.strip(),
            third_party_country=payload.third_party_country.strip() if payload.third_party_country else None,
            third_party_iban=payload.third_party_iban.strip() if payload.third_party_iban else None,
            third_party_swift_code=payload.third_party_swift_code.strip().upper() if payload.third_party_swift_code else None,
            third_party_bank_name=payload.third_party_bank_name.strip() if payload.third_party_bank_name else None,
            relationship_to_supplier=payload.relationship_to_supplier.strip(),
            reason=payload.reason.strip(),
            valid_from=payload.valid_from,
            valid_until=payload.valid_until,
            status=AUTH_PENDING,
            recorded_by=resolved_actor,
            recorded_at=now,
            version=1,
            is_active=True,
            created_at=now,
            updated_at=now,
            created_by=resolved_actor,
            updated_by=resolved_actor,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_id=row.auth_id,
        entity_code=row.auth_code,
        action="CREATE",
        actor=resolved_actor,
        new_data=_snapshot(row),
        summary=f"Recorded third-party payment authorization {row.auth_code} for payment #{row.payment_id}",
    )
    return row


def update_third_party_authorization_service(
    db: Session,
    auth_id: int,
    payload: ThirdPartyAuthUpdate,
    *,
    actor: str,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    submitted = payload.model_dump(exclude_unset=True)
    expected_version = submitted.pop("expected_version", None)
    submitted_version = submitted.pop("version", None)
    effective_version = expected_version if expected_version is not None else submitted_version

    begin_write_tx(db)
    try:
        row = _get_auth(db, auth_id)
        if row.status != AUTH_PENDING:
            _raise_locked_conflict(row)

        old_snap = _snapshot(row)
        eff_from = submitted.get("valid_from", row.valid_from)
        eff_until = submitted.get("valid_until", row.valid_until)
        _validate_date_range(eff_from, eff_until)

        values: Dict[str, Any] = {}
        for field in (
            "third_party_name",
            "third_party_country",
            "third_party_iban",
            "third_party_swift_code",
            "third_party_bank_name",
            "relationship_to_supplier",
            "reason",
            "valid_from",
            "valid_until",
        ):
            if field in submitted:
                val = submitted[field]
                if isinstance(val, str):
                    val = val.strip()
                    if field == "third_party_swift_code" and val:
                        val = val.upper()
                    elif not val and field in (
                        "third_party_country",
                        "third_party_iban",
                        "third_party_swift_code",
                        "third_party_bank_name",
                    ):
                        val = None
                values[field] = val

        values["updated_by"] = resolved_actor
        values["updated_at"] = _now()

        cas_update(
            db,
            PaymentThirdPartyAuthorization,
            auth_id,
            values,
            expected_version=effective_version,
            extra_where=[
                PaymentThirdPartyAuthorization.is_active.is_(True),
                PaymentThirdPartyAuthorization.status == AUTH_PENDING,
            ],
            entity_name="PaymentThirdPartyAuthorization",
            pk_column=PaymentThirdPartyAuthorization.auth_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_locked_conflict,
        )
        db.commit()
        refreshed = _get_auth(db, auth_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_id=auth_id,
        entity_code=refreshed.auth_code,
        action="UPDATE",
        actor=resolved_actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Updated third-party payment authorization {refreshed.auth_code}",
    )
    return refreshed


def upload_third_party_auth_doc_service(
    db: Session,
    auth_id: int,
    *,
    filename: Optional[str],
    content: bytes,
    actor: str,
    expected_version: Optional[int] = None,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    try:
        safe_name = sanitize_filename(filename)
    except ValueError as exc:
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID") from exc
    if len(safe_name) > 120:
        stem, ext = os.path.splitext(safe_name)
        safe_name = f"{stem[: max(1, 120 - len(ext))]}{ext}"

    rel_path = f"{auth_id}/{uuid.uuid4().hex}_{safe_name}"
    root = _upload_root()
    try:
        target_path = resolve_safe_path(rel_path, root)
    except ValueError as exc:
        raise _tpa_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "FA_THIRD_PARTY_DOC_INVALID") from exc

    written_path: Optional[Path] = None
    begin_write_tx(db)
    try:
        row = _get_auth(db, auth_id)
        if row.status != AUTH_PENDING:
            _raise_locked_conflict(row)
        old_snap = _snapshot(row)

        os.makedirs(target_path.parent, exist_ok=True)
        with open(target_path, "wb") as f:
            f.write(content)
        written_path = target_path

        cas_update(
            db,
            PaymentThirdPartyAuthorization,
            auth_id,
            {
                "authorization_doc_path": rel_path,
                "authorization_doc_uploaded_by": resolved_actor,
                "updated_by": resolved_actor,
                "updated_at": _now(),
            },
            expected_version=expected_version,
            extra_where=[
                PaymentThirdPartyAuthorization.is_active.is_(True),
                PaymentThirdPartyAuthorization.status == AUTH_PENDING,
            ],
            entity_name="PaymentThirdPartyAuthorization",
            pk_column=PaymentThirdPartyAuthorization.auth_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_locked_conflict,
        )
        db.commit()
        refreshed = _get_auth(db, auth_id)
    except Exception:
        db.rollback()
        if written_path is not None and written_path.exists():
            try:
                written_path.unlink()
            except OSError:
                logger.warning("Could not clean up orphaned third-party auth document: %s", written_path)
        raise

    # Existing authorization documents are intentionally retained on disk for auditability.
    _audit(
        db,
        entity_id=auth_id,
        entity_code=refreshed.auth_code,
        action="UPLOAD_DOC",
        actor=resolved_actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Uploaded authorization document {safe_name} for {refreshed.auth_code}",
    )
    return refreshed


def approve_third_party_authorization_service(
    db: Session,
    auth_id: int,
    payload: Optional[ThirdPartyAuthApproveRequest] = None,
    *,
    actor: str,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    expected_version = (payload.expected_version or payload.version) if payload else None

    begin_write_tx(db)
    try:
        row = _get_auth(db, auth_id)
        if row.status != AUTH_PENDING:
            _raise_locked_conflict(row)

        # Strict SoD — NO admin bypass. Blocks recorder, doc uploader, and creator (casefolded).
        actor_norm = resolved_actor.strip().casefold()
        forbidden = {
            u.strip().casefold()
            for u in (row.recorded_by, row.authorization_doc_uploaded_by, row.created_by)
            if isinstance(u, str) and u.strip()
        }
        if not actor_norm or actor_norm in forbidden:
            raise _tpa_error(status.HTTP_403_FORBIDDEN, "FA_THIRD_PARTY_SOD_VIOLATION")

        _validate_doc_on_disk(row)
        _validate_date_range(row.valid_from, row.valid_until)
        if row.valid_until is not None and cairo_today() > row.valid_until:
            raise _tpa_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FA_THIRD_PARTY_AUTH_EXPIRED",
                auth_code=row.auth_code,
            )

        payment = require_active(
            db,
            PaymentRequestSession,
            row.payment_id,
            _L_PAYMENT,
            status_code=status.HTTP_404_NOT_FOUND,
        )
        if (payment.status or "").strip().lower() in ("paid", "rejected"):
            raise _tpa_error(
                status.HTTP_409_CONFLICT,
                "FA_THIRD_PARTY_AUTH_LOCKED",
                auth_code=row.auth_code,
                status=payment.status,
            )
        if payment.third_party_auth_id is not None and payment.third_party_auth_id != row.auth_id:
            existing_auth = (
                db.query(PaymentThirdPartyAuthorization)
                .filter(
                    PaymentThirdPartyAuthorization.auth_id == payment.third_party_auth_id,
                    PaymentThirdPartyAuthorization.is_active == True,
                    PaymentThirdPartyAuthorization.status == AUTH_APPROVED,
                )
                .first()
            )
            if existing_auth is not None:
                raise _tpa_error(
                    status.HTTP_409_CONFLICT,
                    "FA_THIRD_PARTY_AUTH_LOCKED",
                    auth_code=existing_auth.auth_code,
                    status=AUTH_APPROVED,
                )

        old_snap = _snapshot(row)
        now = _now()
        cas_update(
            db,
            PaymentThirdPartyAuthorization,
            auth_id,
            {
                "status": AUTH_APPROVED,
                "approved_by": resolved_actor,
                "approved_at": now,
                "rejection_reason": None,
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=expected_version,
            extra_where=[
                PaymentThirdPartyAuthorization.is_active.is_(True),
                PaymentThirdPartyAuthorization.status == AUTH_PENDING,
            ],
            entity_name="PaymentThirdPartyAuthorization",
            pk_column=PaymentThirdPartyAuthorization.auth_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_locked_conflict,
        )

        payment.third_party_auth_id = row.auth_id
        payment.is_third_party_payment = True
        if not (payment.third_party_beneficiary_name or "").strip():
            payment.third_party_beneficiary_name = row.third_party_name
        payment.version = (payment.version or 1) + 1
        payment.updated_by = resolved_actor
        payment.updated_at = now

        db.commit()
        refreshed = _get_auth(db, auth_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_id=auth_id,
        entity_code=refreshed.auth_code,
        action="APPROVE",
        actor=resolved_actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Approved third-party payment authorization {refreshed.auth_code} and linked to payment #{refreshed.payment_id}",
    )
    return refreshed


def reject_third_party_authorization_service(
    db: Session,
    auth_id: int,
    payload: ThirdPartyAuthRejectRequest,
    *,
    actor: str,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    reason = (payload.rejection_reason or "").strip()

    begin_write_tx(db)
    try:
        row = _get_auth(db, auth_id)
        if row.status != AUTH_PENDING:
            _raise_locked_conflict(row)
        if not reason:
            raise _tpa_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FA_THIRD_PARTY_REASON_REQUIRED",
                auth_code=row.auth_code,
            )

        old_snap = _snapshot(row)
        now = _now()
        cas_update(
            db,
            PaymentThirdPartyAuthorization,
            auth_id,
            {
                "status": AUTH_REJECTED,
                "rejection_reason": reason,
                "approved_by": None,
                "approved_at": None,
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=payload.expected_version or payload.version,
            extra_where=[
                PaymentThirdPartyAuthorization.is_active.is_(True),
                PaymentThirdPartyAuthorization.status == AUTH_PENDING,
            ],
            entity_name="PaymentThirdPartyAuthorization",
            pk_column=PaymentThirdPartyAuthorization.auth_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_locked_conflict,
        )

        payment = (
            db.query(PaymentRequestSession)
            .filter(PaymentRequestSession.payment_id == row.payment_id)
            .first()
        )
        if payment is not None and payment.third_party_auth_id == row.auth_id and payment.status != PAYMENT_PAID:
            payment.third_party_auth_id = None
            payment.version = (payment.version or 1) + 1
            payment.updated_by = resolved_actor
            payment.updated_at = now

        db.commit()
        refreshed = _get_auth(db, auth_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_id=auth_id,
        entity_code=refreshed.auth_code,
        action="REJECT",
        actor=resolved_actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Rejected third-party payment authorization {refreshed.auth_code}: {reason}",
    )
    return refreshed


def revoke_third_party_authorization_service(
    db: Session,
    auth_id: int,
    payload: ThirdPartyAuthRevokeRequest,
    *,
    actor: str,
) -> PaymentThirdPartyAuthorization:
    resolved_actor = resolve_actor(actor)
    reason = (payload.reason or "").strip()

    begin_write_tx(db)
    try:
        row = _get_auth(db, auth_id)
        if row.status != AUTH_APPROVED:
            _raise_locked_conflict(row)
        if not reason:
            raise _tpa_error(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "FA_THIRD_PARTY_REASON_REQUIRED",
                auth_code=row.auth_code,
            )

        old_snap = _snapshot(row)
        now = _now()
        cas_update(
            db,
            PaymentThirdPartyAuthorization,
            auth_id,
            {
                "status": AUTH_REVOKED,
                "rejection_reason": reason,
                "updated_by": resolved_actor,
                "updated_at": now,
            },
            expected_version=payload.expected_version or payload.version,
            extra_where=[
                PaymentThirdPartyAuthorization.is_active.is_(True),
                PaymentThirdPartyAuthorization.status == AUTH_APPROVED,
            ],
            entity_name="PaymentThirdPartyAuthorization",
            pk_column=PaymentThirdPartyAuthorization.auth_id,
            current_user_name=resolved_actor,
            on_predicate_mismatch=_raise_locked_conflict,
        )

        payment = (
            db.query(PaymentRequestSession)
            .filter(PaymentRequestSession.payment_id == row.payment_id)
            .first()
        )
        if payment is not None and payment.third_party_auth_id == row.auth_id and payment.status != PAYMENT_PAID:
            payment.third_party_auth_id = None
            payment.version = (payment.version or 1) + 1
            payment.updated_by = resolved_actor
            payment.updated_at = now

        db.commit()
        refreshed = _get_auth(db, auth_id)
    except Exception:
        db.rollback()
        raise

    _audit(
        db,
        entity_id=auth_id,
        entity_code=refreshed.auth_code,
        action="REVOKE",
        actor=resolved_actor,
        old_data=old_snap,
        new_data=_snapshot(refreshed),
        summary=f"Revoked third-party payment authorization {refreshed.auth_code}: {reason}",
    )
    return refreshed
