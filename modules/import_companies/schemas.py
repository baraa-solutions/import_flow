from datetime import date
from datetime import datetime
import json
from typing import Any, Dict, List, Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import EmailStr
from pydantic import field_validator
from pydantic import model_validator


def _parse_json_list_field(value: Any) -> Any:
    if isinstance(value, str):
        if not value.strip():
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
    return value



from pydantic import model_validator


# ==========================================================
# Base Schema
# ==========================================================

class ImportCompanyBase(BaseModel):

    importer_name: str
    entity_type: Literal["LOCAL_IMPORTER", "FOREIGN_EXPORTER"] = "LOCAL_IMPORTER"
    address: str = "Cairo, Egypt"
    country: str = "Egypt"

    importer_id: str | None = None
    importer_id_expiry: date | None = None

    vat_id: str | None = None
    vat_id_expiry: date | None = None

    registration_number: str | None = None
    registration_expiry: date | None = None

    phone: str | None = None
    mobile: str | None = None
    fax: str | None = None
    email: str | None = None
    secondary_email: str | None = None
    website: str | None = None
    nafeza_token: str | None = None

    # Trademark & Quality Certificates
    has_wipo: bool = False
    wipo_number: str | None = None
    has_euipo: bool = False
    euipo_number: str | None = None
    has_global_brand: bool = False
    global_brand_number: str | None = None
    has_iso_9001: bool = False
    iso_9001_number: str | None = None
    nafeza_token_expiry: date | None = None
    wipo_expiry: date | None = None
    euipo_expiry: date | None = None
    global_brand_expiry: date | None = None
    iso_9001_expiry: date | None = None

    has_iso: bool = False
    iso_expiry: date | None = None
    registered_decree_43: bool = False
    decree_43_expiry: date | None = None
    white_list_registered: bool = False
    white_list_expiry: date | None = None
    white_list_distribution_centers: List[Dict[str, Any]] | None = None
    white_list_registered_industries: List[Dict[str, Any]] | None = None

    notes: str | None = None

    _parse_whitelist_lists = field_validator(
        "white_list_distribution_centers", "white_list_registered_industries", mode="before"
    )(_parse_json_list_field)


# ==========================================================
# Create Schema
# ==========================================================

class ImportCompanyCreate(ImportCompanyBase):

    created_by: str | None = None


# ==========================================================
# Update Schema
# ==========================================================

class ImportCompanyUpdate(BaseModel):

    importer_name: str | None = None
    entity_type: Literal["LOCAL_IMPORTER", "FOREIGN_EXPORTER"] | None = None
    address: str | None = None
    country: str | None = None

    importer_id: str | None = None
    importer_id_expiry: date | None = None

    vat_id: str | None = None
    vat_id_expiry: date | None = None

    registration_number: str | None = None
    registration_expiry: date | None = None

    phone: str | None = None
    mobile: str | None = None
    fax: str | None = None
    email: str | None = None
    secondary_email: str | None = None
    website: str | None = None
    nafeza_token: str | None = None

    has_wipo: bool | None = None
    wipo_number: str | None = None
    has_euipo: bool | None = None
    euipo_number: str | None = None
    has_global_brand: bool | None = None
    global_brand_number: str | None = None
    has_iso_9001: bool | None = None
    iso_9001_number: str | None = None
    nafeza_token_expiry: date | None = None
    wipo_expiry: date | None = None
    euipo_expiry: date | None = None
    global_brand_expiry: date | None = None
    iso_9001_expiry: date | None = None

    has_iso: bool | None = None
    iso_expiry: date | None = None
    registered_decree_43: bool | None = None
    decree_43_expiry: date | None = None
    white_list_registered: bool | None = None
    white_list_expiry: date | None = None
    white_list_distribution_centers: List[Dict[str, Any]] | None = None
    white_list_registered_industries: List[Dict[str, Any]] | None = None

    notes: str | None = None

    is_active: bool | None = None

    updated_by: str | None = None

    version: int | None = None

    _parse_whitelist_lists = field_validator(
        "white_list_distribution_centers", "white_list_registered_industries", mode="before"
    )(_parse_json_list_field)


# ==========================================================
# Response Schema
# ==========================================================

class ImportCompanyResponse(ImportCompanyBase):

    company_id: int

    importer_id_days_to_renew: int | None = None
    vat_id_days_to_renew: int | None = None
    registration_days_to_renew: int | None = None
    nafeza_token_days_to_renew: int | None = None
    wipo_days_to_renew: int | None = None
    euipo_days_to_renew: int | None = None
    global_brand_days_to_renew: int | None = None
    iso_9001_days_to_renew: int | None = None
    iso_days_to_renew: int | None = None
    decree_43_days_to_renew: int | None = None
    white_list_days_to_renew: int | None = None

    is_active: bool

    version: int = 1

    created_at: datetime
    updated_at: datetime

    created_by: str | None = None
    updated_by: str | None = None

    # Security: never return plaintext nafeza_token; provide presence flag & masked last-4
    has_nafeza_token: bool = False
    masked_nafeza_token: str | None = None
    nafeza_token: str | None = None

    model_config = ConfigDict(
        from_attributes=True
    )

    @model_validator(mode="after")
    def sanitize_secret_token(self) -> "ImportCompanyResponse":
        raw = self.nafeza_token
        if raw and str(raw).strip():
            self.has_nafeza_token = True
            if not self.masked_nafeza_token:
                from utils.crypto_utils import mask_secret_token
                self.masked_nafeza_token = mask_secret_token(raw)
        elif self.masked_nafeza_token:
            self.has_nafeza_token = True
        self.nafeza_token = None
        return self
