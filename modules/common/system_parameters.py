"""
modules/common/system_parameters.py
Generic key/value system parameters (``system_parameters`` table) for configurable business constants
that are not tariff data, e.g. the air volumetric factor.

Values are stored as text; readers parse them (``get_float_parameter``) and fall back to the documented
default when the row is missing, inactive or unparsable, so a fresh database behaves like the seeded one.
The Alembic migration that creates the table seeds the defaults; ``seed_default_parameters`` inserts any
missing default (insert-only, never overwrites a configured value). It runs on every startup through
``MasterDataSyncService.sync_all`` (``schema_upgrade_service``), so a new key only needs an entry in
``DEFAULT_PARAMETERS``, no migration.

Each default below is the module constant its reader falls back to (checked by tests/unit/test_review_wave_codes.py),
so seeding never changes a computed number. Readers:
- ``INSURANCE_*``: ``modules/cargo_insurance/service.py`` ``load_insurance_rates``
- ``DD_*``: ``modules/demurrage_detention/service.py`` (``default_tariff``, ``_standard_free_days``, cost avoidance);
  the two ``*_TIERS`` keys hold a JSON list read with ``get_parameter`` + ``json.loads`` (``_tiers_parameter``)
- ``settlement.*``: ``modules/financial_settlement/service.py`` ``ESTIMATE_PARAMETER_DEFAULTS`` (PL-08 estimate)
"""
from __future__ import annotations

import logging
import math
import os
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from sqlalchemy import Boolean, Column, DateTime, Integer, String, text
from sqlalchemy.orm import Session

from database.database import Base

logger = logging.getLogger(__name__)

AIR_VOLUMETRIC_KG_PER_CBM = "AIR_VOLUMETRIC_KG_PER_CBM"
DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM = 167.0
EXTERNAL_LLM_PARSING_ENABLED = "EXTERNAL_LLM_PARSING_ENABLED"
DEFAULT_EXTERNAL_LLM_PARSING_ENABLED = False
ETA_ALERT_THRESHOLD_DAYS = "ETA_ALERT_THRESHOLD_DAYS"
DEFAULT_ETA_ALERT_THRESHOLD_DAYS = 1.0

# Air freight suite (modules/air_freight): AWB volumetric divisors, free airport storage, review tolerance.
AIR_VOLUMETRIC_DIVISOR = "AIR_VOLUMETRIC_DIVISOR"
DEFAULT_AIR_VOLUMETRIC_DIVISOR = 6000.0
COURIER_VOLUMETRIC_DIVISOR = "COURIER_VOLUMETRIC_DIVISOR"
DEFAULT_COURIER_VOLUMETRIC_DIVISOR = 5000.0
AIR_FREE_STORAGE_DAYS = "AIR_FREE_STORAGE_DAYS"
DEFAULT_AIR_FREE_STORAGE_DAYS = 3.0
AIR_AWB_WEIGHT_TOLERANCE_PCT = "AIR_AWB_WEIGHT_TOLERANCE_PCT"
DEFAULT_AIR_AWB_WEIGHT_TOLERANCE_PCT = 0.5

# Form 4 Bank SLA (Batch 3 / PR-3B / D17): Cairo business days allowed before bank SLA breach alert.
FORM4_BANK_SLA_BUSINESS_DAYS = "FORM4_BANK_SLA_BUSINESS_DAYS"
DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS = 4

# Route Preference (Batch 5 / PR-5B / D06): minimum historical shipments to recommend a route.
ROUTE_PREF_MIN_SHIPMENTS = "ROUTE_PREF_MIN_SHIPMENTS"
DEFAULT_ROUTE_PREF_MIN_SHIPMENTS = 2

# Single Active Session (Batch B / #5.a): idle timeout in seconds before auto-release after disconnect/crash.
SESSION_IDLE_TIMEOUT_SECONDS = "SESSION_IDLE_TIMEOUT_SECONDS"
DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS = 1800

# key -> (default value as stored text, description)
DEFAULT_PARAMETERS: Dict[str, Tuple[str, str]] = {
    AIR_VOLUMETRIC_KG_PER_CBM: (
        f"{DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM:g}",  # "167"
        "Air freight volumetric factor (kg per CBM) for chargeable weight; used by purchase orders and the CBM calculator",
    ),
    AIR_VOLUMETRIC_DIVISOR: (
        f"{DEFAULT_AIR_VOLUMETRIC_DIVISOR:g}",  # "6000"
        "IATA air freight volumetric divisor (cm3 per kg): volumetric kg = L x W x H (cm) / divisor; air AWB records",
    ),
    COURIER_VOLUMETRIC_DIVISOR: (
        f"{DEFAULT_COURIER_VOLUMETRIC_DIVISOR:g}",  # "5000"
        "Express courier volumetric divisor (cm3 per kg) for courier AWB records",
    ),
    AIR_FREE_STORAGE_DAYS: (
        f"{DEFAULT_AIR_FREE_STORAGE_DAYS:g}",  # "3"
        "Free airport storage days after cargo arrival before storage charges start (air AWB records)",
    ),
    AIR_AWB_WEIGHT_TOLERANCE_PCT: (
        f"{DEFAULT_AIR_AWB_WEIGHT_TOLERANCE_PCT:g}",  # "0.5"
        "Allowed gross / chargeable weight difference (percent) between a draft AWB and the shipment record",
    ),
    ROUTE_PREF_MIN_SHIPMENTS: (
        str(DEFAULT_ROUTE_PREF_MIN_SHIPMENTS),
        "Minimum historical shipments required to recommend a route preference for a supplier (D06)",
    ),
    SESSION_IDLE_TIMEOUT_SECONDS: (
        str(DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS),
        "Idle timeout in seconds before an active user session expires automatically (default 1800 / 30 min)",
    ),
    # ── Cargo insurance (04-05 shared needs) ──
    "INSURANCE_RATE_ICC_A": ("0.0025", "Cargo insurance base rate, Institute Cargo Clauses A (all risks)"),
    "INSURANCE_RATE_AIR_ALL_RISKS": ("0.0020", "Cargo insurance base rate, air cargo all risks"),
    "INSURANCE_RATE_ICC_B": ("0.0015", "Cargo insurance base rate, Institute Cargo Clauses B"),
    "INSURANCE_RATE_ICC_C": ("0.0010", "Cargo insurance base rate, Institute Cargo Clauses C"),
    "INSURANCE_WAR_STRIKES_RATE": ("0.0005", "War & strikes add-on rate on the insured value"),
    "INSURANCE_TAX_RATE": ("0.05", "Cargo insurance tax / stamp duty rate on (net premium + issuance fee)"),
    "INSURANCE_ISSUANCE_FEE": ("15", "Cargo insurance fixed certificate issuance fee (certificate currency)"),
    "INSURANCE_MIN_PREMIUM": ("30", "Cargo insurance minimum net premium (certificate currency)"),
    "INSURANCE_MARKUP": ("0.10", "Cargo insurance insured value markup on CIF (0.10 = 110% CIF)"),
    "INSURANCE_FIXED_AMOUNTS_CURRENCY": (
        "USD",
        "Currency for fixed cargo insurance amounts (issuance fee and minimum premium)",
    ),
    # ── Demurrage & detention defaults without a carrier policy (04-05 shared needs) ──
    "DD_DEFAULT_DEMURRAGE_TIERS": (
        '[{"from_day":1,"to_day":7,"rate_per_day":40.0},{"from_day":8,"to_day":14,"rate_per_day":70.0},'
        '{"from_day":15,"to_day":null,"rate_per_day":120.0}]',
        "Default demurrage tiers (USD per container per day, JSON list) when no carrier policy matches",
    ),
    "DD_DEFAULT_DETENTION_TIERS": (
        '[{"from_day":1,"to_day":7,"rate_per_day":35.0},{"from_day":8,"to_day":14,"rate_per_day":65.0},'
        '{"from_day":15,"to_day":null,"rate_per_day":110.0}]',
        "Default detention tiers (USD per container per day, JSON list) when no carrier policy matches",
    ),
    "DD_DEFAULT_FREE_DAYS_DEMURRAGE": ("5", "Default demurrage free days when no carrier policy matches (Standard shipping line default tariff)"),
    "DD_DEFAULT_FREE_DAYS_DETENTION": ("7", "Default detention free days when no carrier policy matches"),
    "DD_DEFAULT_STORAGE_FREE_DAYS": ("7", "Default port storage free days when no carrier policy matches (Egyptian port terminal standard free time)"),
    "DD_DEFAULT_STORAGE_RATE_EGP": (
        "250",
        "Default port storage rate (EGP per container per day) when no carrier policy matches",
    ),
    "DD_DEFAULT_TARIFF_CURRENCY": (
        "USD",
        "Default currency for demurrage and detention tariffs when no carrier policy matches",
    ),
    "DD_STANDARD_FREE_DAYS": ("5", "Standard free days used for the BK-02 cost-avoidance comparison (carrier standard baseline before negotiation)"),
    "DD_DEFAULT_NEGOTIATED_FREE_DAYS": ("21", "Commercial standard negotiated demurrage free days with shipping lines"),
    "DD_AVOIDANCE_RATE_USD": ("70", "USD per day per container used for the BK-02 estimated cost avoidance"),
    # ── Financial settlement PL-08 estimate constants (09 shared needs) ──
    "settlement.deemed_freight_pct": ("2", "Deemed freight as a percentage of FOB when no freight quote exists (PL-08)"),
    "settlement.deemed_insurance_pct": (
        "1.0",
        "Deemed insurance as a percentage of (goods value + freight) when no insurance certificate exists",
    ),
    "settlement.default_clearance_egp": ("4500", "Default clearance fees (EGP) in the estimated landed cost"),
    "settlement.default_port_handling_egp": ("5000", "Default port handling charges (EGP) in the estimated landed cost"),
    # ── Taxes & VAT defaults ──
    "VAT_STANDARD_RATE": ("14.0", "Standard Egyptian VAT rate percent on professional/clearance services (14.0 = 14%)"),
    "DEFAULT_TARIFF_VAT_RATE": ("14.0", "Default tariff VAT rate percent for Nafeza text parsing fallback"),
    "settlement.default_inland_transport_egp": ("7500", "Default inland transport cost (EGP) in the estimated landed cost"),
    "settlement.default_bank_fees_egp": ("2500", "Default bank fees (EGP) in the estimated landed cost"),
    "settlement.default_other_expenses_egp": ("2000", "Default other expenses (EGP) in the estimated landed cost"),
    EXTERNAL_LLM_PARSING_ENABLED: (
        "false",
        "Enable external LLM document parsing (Gemini/Anthropic/OpenAI) when API keys are configured (default false)",
    ),
    ETA_ALERT_THRESHOLD_DAYS: (
        f"{DEFAULT_ETA_ALERT_THRESHOLD_DAYS:g}",  # "1"
        "Minimum ETA shift in days before emitting an automatic ETA delay/change alert",
    ),
    FORM4_BANK_SLA_BUSINESS_DAYS: (
        str(DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS),  # "4"
        "Bank Form 4 SLA threshold in Cairo business days (excluding Fri/Sat weekend, bank holidays, and deficiency pauses)",
    ),
}


class SystemParameter(Base):
    __tablename__ = "system_parameters"

    param_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    param_key = Column(String(100), nullable=False, unique=True, index=True)
    param_value = Column(String(255), nullable=False)
    description = Column(String(255), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("1"))
    version = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, nullable=True, default=lambda: datetime.now(timezone.utc))
    created_by = Column(String(100), nullable=True)
    updated_at = Column(
        DateTime,
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    updated_by = Column(String(100), nullable=True)


def get_parameter(db: Session, key: str) -> Optional[str]:
    """The stored text of an active parameter, or ``None``."""
    row = (
        db.query(SystemParameter.param_value)
        .filter(SystemParameter.param_key == key, SystemParameter.is_active.is_(True))
        .first()
    )
    return row[0] if row else None


def get_float_parameter(
    db: Session,
    key: str,
    default: float,
    *,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> float:
    """Active parameter parsed as float; ``default`` when missing, unparsable, not finite (NaN / inf) or outside
    the optional inclusive range ``[min_value, max_value]`` (every fallback except "missing" is logged).

    Example: ``get_float_parameter(db, "INSURANCE_TAX_RATE", 0.05, min_value=0, max_value=1)``."""
    raw = get_parameter(db, key)
    if raw is None:
        return default
    try:
        value = float(str(raw).strip())
    except ValueError:
        logger.warning("System parameter %s has a non-numeric value %r; using default %s", key, raw, default)
        return default
    if not math.isfinite(value):
        logger.warning("System parameter %s is not a finite number (%r); using default %s", key, raw, default)
        return default
    if (min_value is not None and value < min_value) or (max_value is not None and value > max_value):
        logger.warning(
            "System parameter %s = %s is outside [%s, %s]; using default %s", key, value, min_value, max_value, default
        )
        return default
    return value


def air_volumetric_kg_per_cbm(db: Session) -> float:
    """The single air volumetric factor (kg per CBM). Non-positive values fall back to the default."""
    value = get_float_parameter(db, AIR_VOLUMETRIC_KG_PER_CBM, DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM)
    if value <= 0:
        logger.warning("System parameter %s must be positive (got %s); using default", AIR_VOLUMETRIC_KG_PER_CBM, value)
        return DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM
    return value


def eta_alert_threshold_days(db: Optional[Session]) -> float:
    """Configurable ETA delta alert threshold in days (default 1.0 day)."""
    if db is None:
        return DEFAULT_ETA_ALERT_THRESHOLD_DAYS
    return get_float_parameter(db, ETA_ALERT_THRESHOLD_DAYS, DEFAULT_ETA_ALERT_THRESHOLD_DAYS, min_value=0.0)


def form4_bank_sla_business_days(db: Optional[Session]) -> int:
    """Configurable Form 4 bank SLA in Cairo business days (positive integer, default 4)."""
    if db is None:
        return DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS
    raw = get_parameter(db, FORM4_BANK_SLA_BUSINESS_DAYS)
    if raw is None:
        return DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS
    try:
        parsed = float(str(raw).strip())
    except ValueError:
        logger.warning(
            "System parameter %s has non-numeric value %r; using default %s",
            FORM4_BANK_SLA_BUSINESS_DAYS,
            raw,
            DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS,
        )
        return DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS
    if not math.isfinite(parsed) or parsed < 1 or not parsed.is_integer():
        logger.warning(
            "System parameter %s must be a positive integer (got %r); using default %s",
            FORM4_BANK_SLA_BUSINESS_DAYS,
            raw,
            DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS,
        )
        return DEFAULT_FORM4_BANK_SLA_BUSINESS_DAYS
    return int(parsed)


def route_pref_min_shipments(db: Optional[Session]) -> int:
    """Configurable minimum historical shipments required for D06 route recommendation (default 2)."""
    if db is None:
        return DEFAULT_ROUTE_PREF_MIN_SHIPMENTS
    raw = get_parameter(db, ROUTE_PREF_MIN_SHIPMENTS)
    if raw is None:
        return DEFAULT_ROUTE_PREF_MIN_SHIPMENTS
    try:
        parsed = float(str(raw).strip())
    except ValueError:
        logger.warning(
            "System parameter %s has non-numeric value %r; using default %s",
            ROUTE_PREF_MIN_SHIPMENTS,
            raw,
            DEFAULT_ROUTE_PREF_MIN_SHIPMENTS,
        )
        return DEFAULT_ROUTE_PREF_MIN_SHIPMENTS
    if not math.isfinite(parsed) or parsed < 1 or not parsed.is_integer():
        logger.warning(
            "System parameter %s must be a positive integer (got %r); using default %s",
            ROUTE_PREF_MIN_SHIPMENTS,
            raw,
            DEFAULT_ROUTE_PREF_MIN_SHIPMENTS,
        )
        return DEFAULT_ROUTE_PREF_MIN_SHIPMENTS
    return int(parsed)


def session_idle_timeout_seconds(db: Optional[Session]) -> int:
    """Configurable single-session idle timeout in seconds.
    Reads active `system_parameters.SESSION_IDLE_TIMEOUT_SECONDS` if configured;
    falls back to `settings.SESSION_IDLE_TIMEOUT_SECONDS` (default 1800s / 30 min)."""
    import settings
    from sqlalchemy.exc import OperationalError

    fallback = int(getattr(settings, "SESSION_IDLE_TIMEOUT_SECONDS", DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS) or DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS)
    if fallback < 1:
        fallback = DEFAULT_SESSION_IDLE_TIMEOUT_SECONDS
    if db is None:
        return fallback
    try:
        raw = get_parameter(db, SESSION_IDLE_TIMEOUT_SECONDS)
    except OperationalError:
        return fallback
    if raw is None:
        return fallback
    try:
        parsed = float(str(raw).strip())
    except ValueError:
        logger.warning(
            "System parameter %s has non-numeric value %r; using default %s",
            SESSION_IDLE_TIMEOUT_SECONDS,
            raw,
            fallback,
        )
        return fallback
    if not math.isfinite(parsed) or parsed < 1 or not parsed.is_integer():
        logger.warning(
            "System parameter %s must be a positive integer (got %r); using default %s",
            SESSION_IDLE_TIMEOUT_SECONDS,
            raw,
            fallback,
        )
        return fallback
    return int(parsed)


def seed_default_parameters(db: Session, actor: str = "system") -> int:
    """Insert every missing default parameter (existing keys, active or not, are left alone). Commits."""
    # Remediate legacy fractional VAT representation only if stored exactly as "0.14"
    legacy_vat = (
        db.query(SystemParameter)
        .filter(
            SystemParameter.param_key == "VAT_STANDARD_RATE",
            SystemParameter.param_value == "0.14",
        )
        .first()
    )
    if legacy_vat:
        from modules.common.record_version import bump_version_only
        bump_version_only(legacy_vat, table_name="system_parameters", db=db)
        legacy_vat.param_value = "14.0"
        legacy_vat.updated_by = actor
        legacy_vat.updated_at = datetime.now(timezone.utc)
        db.commit()

    existing = {k for (k,) in db.query(SystemParameter.param_key).all()}
    added = 0
    for key, (value, description) in DEFAULT_PARAMETERS.items():
        if key in existing:
            continue
        db.add(SystemParameter(param_key=key, param_value=value, description=description, created_by=actor, updated_by=actor))
        added += 1
    if added:
        db.commit()
    return added


def is_external_llm_parsing_enabled(db: Optional[Session] = None) -> bool:
    """True when external LLM document parsing is explicitly enabled via system_parameters or env var."""
    if db is not None:
        raw = get_parameter(db, EXTERNAL_LLM_PARSING_ENABLED)
        if raw is not None:
            return str(raw).strip().lower() in ("true", "1", "yes", "on", "enabled")
    env_val = os.environ.get(EXTERNAL_LLM_PARSING_ENABLED)
    if env_val is not None:
        return str(env_val).strip().lower() in ("true", "1", "yes", "on", "enabled")
    return DEFAULT_EXTERNAL_LLM_PARSING_ENABLED
