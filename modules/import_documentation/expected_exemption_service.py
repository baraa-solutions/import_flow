"""
Batch 4A: Preferential status helpers, expected-exemption detection & idempotent SmartTask creation.

Rules:
- Per-line preferential_status in {'PREFERENTIAL', 'NON_PREFERENTIAL', 'UNDETERMINED'}.
- Legacy NULL maps strictly to 'UNDETERMINED' (NEVER inferred from origin country).
- When a PO or Supplier Invoice line has hs_code + origin_country matching an active
  preferential agreement or GAFTA member (status != 'NOT_APPLIED'), compute an expected
  exemption preview and idempotently create TWO SmartTasks:
    1. Customs Broker verification task (EXPECTED_EXEMPTION_BROKER_TASK)
    2. Supplier follow-up task to request origin certificate (EXPECTED_EXEMPTION_SUPPLIER_TASK)
- STRICTLY NO auto-email / auto-send!
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from modules.common.system_messages import msg, render_en
from modules.customs_tariff import repository as tariff_repo
from modules.customs_tariff.tariff_agreements_service import _resolve_origin_iso2
from modules.document_validity.model import GaftaMemberCountry
from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import SmartTaskCreate
from modules.smart_tasks.service import create_task_service

logger = logging.getLogger(__name__)

PREFERENTIAL_STATUS_VALUES = ("PREFERENTIAL", "NON_PREFERENTIAL", "UNDETERMINED")

BROKER_STEP_CODE = "EXP_EXEMPT_BROKER"
SUPPLIER_STEP_CODE = "EXP_EXEMPT_SUPPLIER"
BROKER_REMINDER_TYPE = "Expected Exemption Broker Check"
SUPPLIER_REMINDER_TYPE = "Expected Exemption Supplier Follow-up"


def normalize_optional_preferential_status(value: Optional[str]) -> Optional[str]:
    """Validate/normalize an optional preferential_status for DB storage. None/blank -> None."""
    if value is None:
        return None
    cleaned = str(value).strip().upper()
    if not cleaned:
        return None
    if cleaned not in PREFERENTIAL_STATUS_VALUES:
        raise ValueError(
            f"preferential_status must be one of {', '.join(PREFERENTIAL_STATUS_VALUES)}"
        )
    return cleaned


def resolve_preferential_status(
    explicit_status: Optional[str],
    legacy_flag: Optional[bool] = None,
) -> str:
    """Resolve effective 3-state preferential status. Never infers from origin country."""
    norm = normalize_optional_preferential_status(explicit_status)
    if norm is not None:
        return norm
    if legacy_flag is True:
        return "PREFERENTIAL"
    if legacy_flag is False:
        return "NON_PREFERENTIAL"
    return "UNDETERMINED"


def derive_legacy_flag_from_status(pref_status: Optional[str]) -> Optional[bool]:
    """Map 3-state preferential_status to legacy nullable bool."""
    if pref_status == "PREFERENTIAL":
        return True
    if pref_status == "NON_PREFERENTIAL":
        return False
    return None


def find_matching_exemption_agreement(
    db: Session,
    hs_code: Optional[str],
    origin_country: Optional[str],
    on_date: Optional[date] = None,
) -> Optional[Dict[str, Any]]:
    """
    Check active preferential_agreements (HS + origin + date) and gafta_member_countries
    (application_status != 'NOT_APPLIED'). Returns match metadata or None.
    """
    clean_hs = (hs_code or "").strip()
    if not clean_hs or not origin_country:
        return None

    target_date = on_date or date.today()
    origin_iso = _resolve_origin_iso2(db, origin_val=origin_country)
    if not origin_iso:
        return None

    agreements = tariff_repo.get_agreements_by_hs_code(
        db, clean_hs, origin_country=origin_iso, on_date=target_date
    )
    if agreements:
        ag = agreements[0]
        return {
            "source": "PREFERENTIAL_AGREEMENT",
            "agreement_name": ag.agreement_name,
            "required_document": ag.required_document or "Preferential Certificate of Origin",
            "publication_notice": ag.publication_notice,
            "hs_code": clean_hs,
            "origin_country": origin_iso,
        }

    # Check GAFTA member countries (status != 'NOT_APPLIED')
    gafta = (
        db.query(GaftaMemberCountry)
        .filter(
            GaftaMemberCountry.country_code == origin_iso,
            GaftaMemberCountry.is_active == True,  # noqa: E712
            GaftaMemberCountry.application_status != "NOT_APPLIED",
        )
        .first()
    )
    if gafta:
        return {
            "source": "GAFTA",
            "agreement_name": f"GAFTA ({gafta.country_name_en})",
            "required_document": "Arab Certificate of Origin (GAFTA) & Direct Transport Proof",
            "publication_notice": gafta.source_tag,
            "gafta_status": gafta.application_status,
            "free_zone_warning": bool(gafta.free_zone_warning),
            "hs_code": clean_hs,
            "origin_country": origin_iso,
        }

    return None


def _task_marker(ref_type: str, ref_id: int, clean_hs: str, origin_iso: str, role: str) -> str:
    return f"[expected_exemption:{ref_type}:{ref_id}:{clean_hs}:{origin_iso}:{role}]"


def _marker_exists(db: Session, step_code: str, marker: str) -> bool:
    return (
        db.query(SmartTask.task_id)
        .filter(
            SmartTask.is_active == True,  # noqa: E712
            SmartTask.step_code == step_code,
            SmartTask.notes.contains(marker),
        )
        .first()
        is not None
    )


def ensure_expected_exemption_tasks(
    db: Session,
    *,
    ref_type: str,
    ref_id: int,
    ref_code: str,
    import_file_id: Optional[int],
    lines: Sequence[Dict[str, Any]],
    on_date: Optional[date] = None,
    actor: Optional[str] = None,
    commit: bool = True,
) -> List[SmartTask]:
    """
    Evaluate lines for expected preferential exemptions and idempotently create SmartTasks:
      1. Broker verification task (check agreement eligibility & conditions)
      2. Supplier follow-up task (request origin certificate — STRICTLY NO auto-send!)
    """
    created: List[SmartTask] = []
    seen_pairs: set[tuple[str, str]] = set()
    actor_name = actor or "Expected Exemption Engine"
    today_iso = (on_date or date.today()).isoformat()

    for line in lines:
        hs_code = (line.get("hs_code") or "").strip()
        origin_raw = (line.get("origin_country") or "").strip()
        if not hs_code or not origin_raw:
            continue

        match = find_matching_exemption_agreement(db, hs_code, origin_raw, on_date=on_date)
        if not match:
            continue

        clean_hs = hs_code.replace(".", "").replace(" ", "")
        origin_iso = match["origin_country"]
        pair_key = (clean_hs, origin_iso)
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)

        params = {
            "ref_code": ref_code,
            "agreement_name": match["agreement_name"],
            "origin_country": origin_iso,
            "hs_code": hs_code,
        }

        specs = (
            (
                "BROKER",
                BROKER_STEP_CODE,
                BROKER_REMINDER_TYPE,
                "EXPECTED_EXEMPTION_BROKER_TASK",
                "Customs Broker",
            ),
            (
                "SUPPLIER",
                SUPPLIER_STEP_CODE,
                SUPPLIER_REMINDER_TYPE,
                "EXPECTED_EXEMPTION_SUPPLIER_TASK",
                "Logistics Officer",
            ),
        )
        for role, step_code, reminder_type, msg_code, assignee in specs:
            marker = _task_marker(ref_type, ref_id, clean_hs, origin_iso, role)
            if _marker_exists(db, step_code, marker):
                continue

            m = msg(msg_code, **params)
            title = render_en(m.code, m.params, "title")
            body = render_en(m.code, m.params, "body")
            notes = (
                f"{marker} | Agreement: {match['agreement_name']} | "
                f"Required doc: {match['required_document']} | Manual follow-up only (no auto-send)"
            )
            schema = SmartTaskCreate(
                title=title[:255],
                description=body,
                task_type="System Generated",
                import_file_id=import_file_id,
                phase_name="Phase 2: Customs & Origin Prep",
                assigned_user=assignee,
                priority="High",
                reminder_type=reminder_type,
                reminder_date=today_iso,
                status="Pending",
                notes=notes,
            )
            task = create_task_service(
                db,
                schema,
                user_name=actor_name,
                msg_code=m.code,
                msg_params=m.params,
                step_code=step_code,
                commit=False,
            )
            created.append(task)

    if created and commit:
        db.commit()
        for task in created:
            db.refresh(task)
    elif created:
        db.flush()

    return created


def safe_ensure_expected_exemption_tasks(
    db: Session,
    *,
    ref_type: str,
    ref_id: int,
    ref_code: str,
    import_file_id: Optional[int],
    lines: Sequence[Dict[str, Any]],
    on_date: Optional[date] = None,
    actor: Optional[str] = None,
) -> List[SmartTask]:
    """Non-blocking wrapper so PO/invoice saves never fail due to expected-exemption task errors.

    Uses a savepoint (``begin_nested``) so a failure never rolls back the caller's outer
    session or expires already-persisted/flushed entities (e.g. ``MasterItemService.sync_po_items``).
    """
    try:
        with db.begin_nested():
            created = ensure_expected_exemption_tasks(
                db,
                ref_type=ref_type,
                ref_id=ref_id,
                ref_code=ref_code,
                import_file_id=import_file_id,
                lines=lines,
                on_date=on_date,
                actor=actor,
                commit=False,
            )
        if created:
            db.commit()
            for task in created:
                db.refresh(task)
        return created
    except Exception:
        logger.exception(
            "Non-blocking expected exemption task generation failed for %s #%s",
            ref_type,
            ref_id,
        )
        return []
