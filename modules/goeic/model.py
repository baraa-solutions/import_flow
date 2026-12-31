from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import unicodedata

logger = logging.getLogger(__name__)
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database.database import Base


class CompanyGoeicRegistration(Base):
    """
    GOEIC Registration Model for Egyptian Import Compliance
    Governs Decree 43/2016 (Qualified Factory Registration) & White List 770/2005.
    Validity is dynamically computed based on active underlying certificates.
    """
    __tablename__ = "company_goeic_registrations"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True,
    )

    company_id = Column(
        Integer,
        ForeignKey("import_companies.company_id"),
        nullable=False,
        index=True,
    )

    registration_type = Column(
        String(20),
        nullable=False,
        comment="'DECREE_43' or 'WHITE_LIST_770'",
    )

    status = Column(
        String(25),
        nullable=False,
        default="NOT_REQUIRED",
        comment="'NOT_REQUIRED', 'IN_PROGRESS', 'ACTIVE', 'GRACE_PERIOD', 'SUSPENDED_EXPIRED'",
    )

    decree_number = Column(
        String(50),
        nullable=True,
    )

    list_number = Column(
        String(50),
        nullable=True,
    )

    issue_date = Column(
        Date,
        nullable=True,
    )

    decree_pdf_url = Column(
        String(500),
        nullable=True,
    )

    approved_brands = Column(
        Text,
        nullable=True,
    )

    # JSON Array for factories and origins: [{"factory": "...", "country": "..."}]
    approved_factories_and_origins = Column(
        Text,
        nullable=True,
    )

    # JSON Array for approved HS codes: ["9403", "9401"]
    approved_hs_codes = Column(
        Text,
        nullable=True,
    )

    # JSON Array for White List distribution centers: [{"name": "...", "country": "...", "address": "..."}]
    approved_distribution_centers = Column(
        Text,
        nullable=True,
    )

    notes = Column(
        Text,
        nullable=True,
    )

    # ==================================================
    # System Fields
    # ==================================================
    is_active = Column(
        Boolean,
        default=True,
        nullable=False,
    )
    version = Column(Integer, nullable=False, default=1, server_default="1")

    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    created_by = Column(
        String(100),
        nullable=True,
    )

    updated_by = Column(
        String(100),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "registration_type", name="uq_company_goeic_type"),
    )

    # Relationship to tracking steps
    steps = relationship(
        "CompanyRegistrationStep",
        back_populates="registration",
        cascade="all, delete-orphan",
        order_by="CompanyRegistrationStep.step_order",
    )

    @property
    def parsed_factories_and_origins(self) -> List[dict]:
        """Parse stored JSON factories into python list."""
        if not self.approved_factories_and_origins:
            return []
        try:
            return json.loads(self.approved_factories_and_origins)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.exception("Failed deserializing approved_factories_and_origins for registration_id=%s: %s", getattr(self, "registration_id", None), exc)
            return []

    @property
    def parsed_hs_codes(self) -> List[str]:
        """Parse stored JSON HS codes into python list."""
        if not self.approved_hs_codes:
            return []
        try:
            return json.loads(self.approved_hs_codes)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.exception("Failed deserializing approved_hs_codes for registration_id=%s: %s", getattr(self, "registration_id", None), exc)
            return []

    @property
    def parsed_distribution_centers(self) -> List[Dict[str, Any]]:
        """Parse stored JSON distribution centers into normalized dicts."""
        return parse_distribution_centers(self.approved_distribution_centers)


_CANONICAL_COUNTRIES = {
    "cn": "china",
    "china": "china",
    "de": "germany",
    "germany": "germany",
    "eg": "egypt",
    "egypt": "egypt",
    "it": "italy",
    "italy": "italy",
    "tr": "turkey",
    "turkey": "turkey",
    "us": "usa",
    "usa": "usa",
    "united states": "usa",
    "uk": "united kingdom",
    "gb": "united kingdom",
    "united kingdom": "united kingdom",
    "es": "spain",
    "spain": "spain",
    "fr": "france",
    "france": "france",
    "jp": "japan",
    "japan": "japan",
    "kr": "korea",
    "korea": "korea",
    "in": "india",
    "india": "india",
    "cz": "czech republic",
    "czech republic": "czech republic",
}

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:gmbh|s\.?\s*p\.?\s*a\.?|s\.?\s*a\.?\s*s\.?|s\.?\s*a\.?|sas|spa|co|kg|ltd|limited|inc)\b"
)
_ARABIC_NUMERALS_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_INVISIBLE_FORMAT_RE = re.compile(r"[\u200C-\u200F\u061C\u202A-\u202E\u2060-\u206F\uFEFF\u00AD]")
_SPACE_LIKE_RE = re.compile(r"[\s\u00A0\u1680\u180E\u2000-\u200B\u202F\u205F\u3000]+")
_ARABIC_DIACRITICS_TATWEEL_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_ALEF_VARIANTS_RE = re.compile(r"[أإآٱ]")


def normalize_industry_name(value: Optional[str]) -> str:
    """
    Normalize industry/factory names for matching only (never for storage or display):
    - Unicode NFKC normalization
    - Strip invisible formatting characters and unify whitespace (multiple, NBSP, ZWSP)
    - Strip Arabic tashkeel (harakat) and tatweel (kashida)
    - Unify Arabic-Indic digits (٠-٩, ۰-۹) to Western ASCII digits (0-9)
    - Unify Arabic letter variants (أ/إ/آ/ٱ -> ا, ة -> ه, ى -> ي)
    - Unicode casefold for English/Latin text
    """
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _INVISIBLE_FORMAT_RE.sub("", text)
    text = _SPACE_LIKE_RE.sub(" ", text)
    text = _ARABIC_DIACRITICS_TATWEEL_RE.sub("", text)
    text = text.translate(_ARABIC_NUMERALS_TRANS)
    text = _ALEF_VARIANTS_RE.sub("ا", text)
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = text.casefold()
    return " ".join(text.split())


def canonical_country(country: Optional[str]) -> str:
    raw = " ".join((country or "").strip().lower().split())
    if not raw:
        return ""
    return _CANONICAL_COUNTRIES.get(raw, raw)


def normalize_factory_name(name: Optional[str]) -> str:
    if not name:
        return ""
    text = normalize_industry_name(name)
    text = _LEGAL_SUFFIX_RE.sub(" ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    text = _LEGAL_SUFFIX_RE.sub(" ", text)
    return " ".join(text.split())


def match_hs_code(approved_hs_list: list, target_hs: str) -> bool:
    """Checks whether the target HS code or its prefix exists within approved HS codes."""
    if not approved_hs_list:
        return False
    clean_target = re.sub(r"[\s.]+", "", str(target_hs or ""))
    if not clean_target:
        return False
    for app in approved_hs_list:
        clean_app = re.sub(r"[\s.]+", "", str(app or ""))
        if not clean_app:
            continue
        if clean_target == clean_app or clean_target.startswith(clean_app) or clean_app.startswith(clean_target):
            return True
    return False


def parse_distribution_centers(value: Any) -> List[Dict[str, Any]]:
    """Normalize JSON text / list / comma-separated string into distribution center dicts."""
    raw_items = _load_json_items(value)
    centers: List[Dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("center_name") or item.get("warehouse") or "").strip()
            if not name:
                continue
            centers.append({
                "name": name,
                "country": (str(item["country"]).strip() if item.get("country") else None),
                "address": (str(item["address"]).strip() if item.get("address") else None),
            })
        elif isinstance(item, str) and item.strip():
            centers.append({"name": item.strip(), "country": None, "address": None})
    return centers


def parse_registered_industries(value: Any) -> List[Dict[str, Any]]:
    """Normalize JSON text / list into registered factory/industry scope dicts."""
    raw_items = _load_json_items(value)
    industries: List[Dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, dict):
            factory = str(
                item.get("factory")
                or item.get("factory_name")
                or item.get("manufacturer")
                or item.get("name")
                or ""
            ).strip()
            raw_hs = item.get("hs_codes")
            if raw_hs is None:
                raw_hs = item.get("approved_hs_codes")
            if isinstance(raw_hs, str):
                hs_codes = [c.strip() for c in re.split(r"[,\n;]+", raw_hs) if c.strip()]
            elif isinstance(raw_hs, list):
                hs_codes = [str(c).strip() for c in raw_hs if str(c or "").strip()]
            else:
                hs_codes = []
            if not factory and not hs_codes:
                continue
            industries.append({
                "factory": factory,
                "country": (str(item["country"]).strip() if item.get("country") else None),
                "industry": (str(item["industry"]).strip() if item.get("industry") else None),
                "hs_codes": hs_codes,
            })
        elif isinstance(item, str) and item.strip():
            industries.append({"factory": item.strip(), "country": None, "industry": None, "hs_codes": []})
    return industries


def serialize_json_entries(entries: Optional[List[Dict[str, Any]]]) -> Optional[str]:
    if not entries:
        return None
    return json.dumps(entries, ensure_ascii=False)


def parse_approved_brands(value: Any) -> List[str]:
    """Normalize JSON text / list / comma-separated string into non-empty brand names."""
    raw_items = _load_json_items(value)
    brands: List[str] = []
    for item in raw_items:
        if isinstance(item, dict):
            name = str(item.get("brand") or item.get("brand_name") or item.get("name") or "").strip()
            if name:
                brands.append(name)
        elif isinstance(item, str) and item.strip():
            brands.append(item.strip())
    return brands


def evaluate_whitelist_item_scope(
    registered_industries: List[Dict[str, Any]],
    hs_code: str,
    factory_name: Optional[str] = None,
    country_of_origin: Optional[str] = None,
    industry: Optional[str] = None,
    brand_name: Optional[str] = None,
    approved_brands: Any = None,
) -> Tuple[bool, str]:
    """
    Compare a shipment item against registered White List industries/factories (and optionally brand).
    Returns (in_scope, status) where status is:
      - LEGACY_UNRESTRICTED: whitelist enabled without recorded industry/factory scope (and no brand check)
      - MATCHED: item matches at least one registered factory/industry + HS scope (and brand when provided)
      - FACTORY_MISMATCH: HS code matches a registered entry but factory/country does not
      - HS_MISMATCH: no registered entry covers the item HS code
      - BRAND_MISMATCH: factory/HS matched (or unrestricted), but brand_name is not in approved_brands
    """
    def _brand_matches() -> bool:
        req_brand = normalize_industry_name(brand_name)
        if not req_brand:
            return True
        brand_list = parse_approved_brands(approved_brands)
        if not brand_list:
            return True
        return req_brand in {normalize_industry_name(b) for b in brand_list if b}

    if not registered_industries:
        if not _brand_matches():
            return (False, "BRAND_MISMATCH")
        return (True, "LEGACY_UNRESTRICTED")

    req_factory = normalize_factory_name(factory_name)
    req_country = canonical_country(country_of_origin)
    req_industry = normalize_industry_name(industry)
    hs_matched_any = False

    for entry in registered_industries:
        entry_hs = entry.get("hs_codes") or []
        if entry_hs and not match_hs_code(entry_hs, hs_code):
            continue
        hs_matched_any = True

        entry_country = canonical_country(entry.get("country"))
        if entry_country and req_country and entry_country != req_country:
            continue

        entry_factory = normalize_factory_name(entry.get("factory"))
        if entry_factory:
            if not req_factory or req_factory != entry_factory:
                continue

        entry_industry = normalize_industry_name(entry.get("industry"))
        if entry_industry and req_industry and entry_industry != req_industry:
            continue

        if not _brand_matches():
            return (False, "BRAND_MISMATCH")
        return (True, "MATCHED")

    return (False, "FACTORY_MISMATCH" if hs_matched_any else "HS_MISMATCH")


def _load_json_items(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    if isinstance(value, str):
        val_str = value.strip()
        if not val_str:
            return []
        try:
            parsed = json.loads(val_str)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
            return [str(parsed)]
        except (json.JSONDecodeError, TypeError):
            return [p.strip() for p in val_str.split(",") if p.strip()]
    return []


class CompanyRegistrationStep(Base):
    """
    GOEIC Registration Step Tracker
    Tracks sequential progress of company qualification and registration.
    """
    __tablename__ = "company_registration_steps"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True,
        index=True,
    )

    registration_id = Column(
        Integer,
        ForeignKey("company_goeic_registrations.id"),
        nullable=False,
        index=True,
    )

    step_order = Column(
        Integer,
        nullable=False,
    )

    step_title = Column(
        String(300),
        nullable=False,
    )

    step_description = Column(
        Text,
        nullable=True,
    )

    is_completed = Column(
        Boolean,
        default=False,
        nullable=False,
    )

    completed_at = Column(
        Date,
        nullable=True,
    )

    completed_by = Column(
        String(100),
        nullable=True,
    )

    notes = Column(
        Text,
        nullable=True,
    )

    document_url = Column(
        String(500),
        nullable=True,
    )
    version = Column(Integer, nullable=False, default=1, server_default="1")

    # ==================================================
    # System Fields
    # ==================================================
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    registration = relationship(
        "CompanyGoeicRegistration",
        back_populates="steps",
    )
