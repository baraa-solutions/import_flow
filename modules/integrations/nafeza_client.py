import logging
import os
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, Optional, List, Callable

import httpx
from fastapi import HTTPException, status

from .pki_signer import PKISignerService
from .integration_mode import (
    IntegrationProvider,
    ensure_mode_allowed,
    select_integration_mode,
    simulation_flags,
)

from modules.cargox.mock_mode import is_cargox_mock_mode
from modules.common.secrets_config import sanitize_log_message

logger = logging.getLogger(__name__)

DEFAULT_TRACKING_MODE = "MOCK"
DEFAULT_TRACKING_TIMEOUT_SECONDS = 5.0
DEFAULT_TRACKING_MAX_RETRIES = 2
DEFAULT_TRACKING_BACKOFF_SECONDS = 0.25
_RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})


def _parse_iso_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Invalid datetime payload")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _parse_iso_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    dt = _parse_iso_datetime(value)
    return dt.date() if dt is not None else None


@dataclass
class ExternalTrackingResult:
    """Normalized result from either MOCK simulator or LIVE external tracking carrier/aggregator API."""

    ok: bool
    status: str  # OK | MOCK | TIMEOUT | INVALID_RESPONSE | SOURCE_UNAVAILABLE | UNCONFIGURED
    source_mode: str  # MOCK | LIVE
    source_name: str
    tracking_ref: str
    synced_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    eta: Optional[datetime] = None
    current_location: Optional[str] = None
    latest_move: Optional[str] = None
    milestone: Optional[str] = None
    is_arrived: bool = False
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    speed_knots: Optional[float] = None
    container_status: Optional[str] = None
    discharge_date: Optional[date] = None
    gate_out_date: Optional[date] = None
    empty_returned_date: Optional[date] = None
    retry_count: int = 0
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    raw_events: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class NafezaBankLinkEventMessage:
    """Normalized bank linkage confirmation message received from Nafeza single-window."""

    import_file_code: str
    external_message_ref: str
    accepted_at: datetime
    source: str
    bank_code: Optional[str] = None
    bank_name: Optional[str] = None
    mts_certificate_number: Optional[str] = None
    integration_mode: str = "MOCK"
    is_simulated: bool = True
    raw_status: str = "ACCEPTED"


class ExternalTrackingInterface(ABC):
    """Unified interface for external vessel/container tracking and Nafeza confirmation queries."""

    source_mode: str = DEFAULT_TRACKING_MODE

    @abstractmethod
    def fetch_vessel_tracking(
        self,
        tracking_ref: str,
        *,
        carrier_name: Optional[str] = None,
        imo_number: Optional[str] = None,
        pod_port_code: Optional[str] = None,
    ) -> ExternalTrackingResult:
        """Fetch latest vessel ETA & voyage milestone for a B/L, booking ref, or vessel IMO."""

    @abstractmethod
    def fetch_container_tracking(
        self,
        container_number: str,
        *,
        carrier_name: Optional[str] = None,
        bl_number: Optional[str] = None,
    ) -> ExternalTrackingResult:
        """Fetch latest container lifecycle milestones (discharge, gate-out, empty return)."""

    @abstractmethod
    def fetch_nafeza_bank_link_confirmation(
        self,
        *,
        import_file_code: str,
        acid_number: Optional[str] = None,
    ) -> Optional[NafezaBankLinkEventMessage]:
        """Poll Nafeza MTS for an incoming bank linkage acceptance event."""


def is_mock_bank_link_explicitly_allowed() -> bool:
    """True only when server env explicitly enables ALLOW_MOCK_BANK_LINK."""
    return os.getenv("ALLOW_MOCK_BANK_LINK", "").strip().lower() in ("true", "1", "yes")


def is_production_integration_mode(db=None) -> bool:
    """
    Unified fail-closed production check for Nafeza / bank-link mock guards.
    Returns True if ANY production signal is active OR if reading system_parameters fails:
    - settings.IS_PRODUCTION_BUILD is True
    - CARGOX_MOCK_MODE is disabled (not true/1/yes when set)
    - NAFEZA_INTEGRATION_MODE is in ('PRODUCTION', 'LIVE')
    - EXTERNAL_TRACKING_MODE (env or system_parameters) is in ('LIVE', 'PRODUCTION')
    - Reading EXTERNAL_TRACKING_MODE from system_parameters raises an exception (warning logged)
    """
    import settings

    if getattr(settings, "IS_PRODUCTION_BUILD", False):
        return True

    if not is_cargox_mock_mode():
        return True

    nafeza_mode = os.getenv("NAFEZA_INTEGRATION_MODE", "").strip().upper()
    if nafeza_mode in ("PRODUCTION", "LIVE"):
        return True

    env_tracking_mode = os.getenv("EXTERNAL_TRACKING_MODE", "").strip().upper()
    if env_tracking_mode in ("LIVE", "PRODUCTION"):
        return True

    if db is not None:
        try:
            from modules.common.system_parameters import get_parameter
            db_mode = (get_parameter(db, "EXTERNAL_TRACKING_MODE") or "").strip().upper()
            if db_mode in ("LIVE", "PRODUCTION"):
                return True
        except Exception as exc:
            logger.warning(
                "Failed to read EXTERNAL_TRACKING_MODE from system_parameters; failing closed as production: %s",
                exc,
            )
            return True

    return False


def is_mock_bank_link_allowed(db=None) -> bool:
    """True only in non-production environments when ALLOW_MOCK_BANK_LINK is explicitly enabled."""
    if is_production_integration_mode(db=db):
        return False
    return is_mock_bank_link_explicitly_allowed()


def get_external_tracking_mode(db=None, explicit_mode: Optional[str] = None) -> str:
    """Resolve tracking mode from explicit arg -> env -> SystemParameter -> MOCK (fail-safe default)."""
    if explicit_mode and str(explicit_mode).strip():
        candidate = str(explicit_mode).strip().upper()
        return "LIVE" if candidate in ("LIVE", "PRODUCTION") else "MOCK"

    env_mode = os.getenv("EXTERNAL_TRACKING_MODE", "").strip().upper()
    if env_mode:
        return "LIVE" if env_mode in ("LIVE", "PRODUCTION") else "MOCK"

    if db is not None:
        try:
            from modules.common.system_parameters import get_parameter
            db_mode = (get_parameter(db, "EXTERNAL_TRACKING_MODE") or "").strip().upper()
            if db_mode in ("LIVE", "PRODUCTION"):
                return "LIVE"
        except Exception as exc:
            logger.exception("Failed to read EXTERNAL_TRACKING_MODE from system_parameters: %s", exc)
            raise

    return DEFAULT_TRACKING_MODE


def get_tracking_integration_status(db=None) -> Dict[str, Any]:
    """Return safe configuration status (without exposing any secret or API key)."""
    mode = get_external_tracking_mode(db=db)
    tracking_url = os.getenv("EXTERNAL_TRACKING_API_URL", "").strip()
    tracking_key = os.getenv("EXTERNAL_TRACKING_API_KEY", "").strip()
    nafeza_url = os.getenv("NAFEZA_API_URL", "").strip()
    nafeza_key = os.getenv("NAFEZA_API_KEY", "").strip()
    nafeza_secret = os.getenv("NAFEZA_WEBHOOK_SECRET", "").strip()

    missing: List[str] = []
    if not tracking_url:
        missing.append("EXTERNAL_TRACKING_API_URL")
    if not tracking_key:
        missing.append("EXTERNAL_TRACKING_API_KEY")
    if not nafeza_url:
        missing.append("NAFEZA_API_URL")
    if not nafeza_key:
        missing.append("NAFEZA_API_KEY")
    if not nafeza_secret:
        missing.append("NAFEZA_WEBHOOK_SECRET")

    timeout = float(os.getenv("EXTERNAL_TRACKING_TIMEOUT_SECONDS", str(DEFAULT_TRACKING_TIMEOUT_SECONDS)) or DEFAULT_TRACKING_TIMEOUT_SECONDS)
    retries = int(os.getenv("EXTERNAL_TRACKING_MAX_RETRIES", str(DEFAULT_TRACKING_MAX_RETRIES)) or DEFAULT_TRACKING_MAX_RETRIES)

    return {
        "mode": mode,
        "is_mock": mode != "LIVE",
        "is_live_configured": bool(tracking_url and tracking_key),
        "is_nafeza_live_configured": bool(nafeza_url and nafeza_key and nafeza_secret),
        "timeout_seconds": timeout,
        "max_retries": retries,
        "missing_requirements": missing,
    }


class MockExternalTrackingClient(ExternalTrackingInterface):
    """Explicitly labeled MOCK client used by default when external carrier/Nafeza gateways are unconfigured."""

    source_mode = "MOCK"

    def fetch_vessel_tracking(
        self,
        tracking_ref: str,
        *,
        carrier_name: Optional[str] = None,
        imo_number: Optional[str] = None,
        pod_port_code: Optional[str] = None,
    ) -> ExternalTrackingResult:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return ExternalTrackingResult(
            ok=True,
            status="MOCK",
            source_mode="MOCK",
            source_name="MOCK_TRACKING_SIMULATOR",
            tracking_ref=tracking_ref,
            synced_at=now,
            current_location=pod_port_code or "Simulation Mode (Local Snapshot)",
            latest_move="MOCK_SIMULATED_STATUS",
            milestone="In Transit",
            is_arrived=False,
        )

    def fetch_container_tracking(
        self,
        container_number: str,
        *,
        carrier_name: Optional[str] = None,
        bl_number: Optional[str] = None,
    ) -> ExternalTrackingResult:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return ExternalTrackingResult(
            ok=True,
            status="MOCK",
            source_mode="MOCK",
            source_name="MOCK_TRACKING_SIMULATOR",
            tracking_ref=container_number,
            synced_at=now,
            current_location="Simulation Mode (No external DCSA call executed)",
            latest_move="MOCK_CONTAINER_SNAPSHOT",
            container_status="IN_TRANSIT",
        )

    def fetch_nafeza_bank_link_confirmation(
        self,
        *,
        import_file_code: str,
        acid_number: Optional[str] = None,
    ) -> Optional[NafezaBankLinkEventMessage]:
        now = datetime.now(timezone.utc)
        deterministic_suffix = (acid_number or import_file_code).replace(" ", "").upper()
        return NafezaBankLinkEventMessage(
            import_file_code=import_file_code,
            external_message_ref=f"NAF-BNK-MOCK-{deterministic_suffix}",
            accepted_at=now,
            source="NAFEZA_MTS_MOCK",
            mts_certificate_number=f"MTS-MOCK-{deterministic_suffix[:12]}",
            integration_mode="MOCK",
            is_simulated=True,
            raw_status="SIMULATED_LINKED_TO_BANK",
        )


class LiveHttpExternalTrackingClient(ExternalTrackingInterface):
    """Real HTTP implementation (DCSA-style carrier tracking & Nafeza MTS status) with bounded retries and log sanitization."""

    source_mode = "LIVE"

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        nafeza_url: Optional[str] = None,
        nafeza_api_key: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        backoff_seconds: Optional[float] = None,
        transport: Optional[httpx.BaseTransport] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ):
        self.base_url = (base_url if base_url is not None else os.getenv("EXTERNAL_TRACKING_API_URL", "")).strip().rstrip("/")
        self.api_key = (api_key if api_key is not None else os.getenv("EXTERNAL_TRACKING_API_KEY", "")).strip()
        self.nafeza_url = (nafeza_url if nafeza_url is not None else os.getenv("NAFEZA_API_URL", "")).strip().rstrip("/")
        self.nafeza_api_key = (nafeza_api_key if nafeza_api_key is not None else os.getenv("NAFEZA_API_KEY", "")).strip()
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.getenv("EXTERNAL_TRACKING_TIMEOUT_SECONDS", str(DEFAULT_TRACKING_TIMEOUT_SECONDS))
        )
        self.max_retries = max(
            0,
            int(
                max_retries
                if max_retries is not None
                else os.getenv("EXTERNAL_TRACKING_MAX_RETRIES", str(DEFAULT_TRACKING_MAX_RETRIES))
            ),
        )
        self.backoff_seconds = float(
            backoff_seconds
            if backoff_seconds is not None
            else os.getenv("EXTERNAL_TRACKING_BACKOFF_SECONDS", str(DEFAULT_TRACKING_BACKOFF_SECONDS))
        )
        self._transport = transport
        self._sleep = sleep_fn or time.sleep

    def _get_json(
        self,
        url: str,
        *,
        api_key: str,
        params: Dict[str, Any],
    ) -> tuple[Optional[Dict[str, Any]], int, Optional[str], Optional[str], Optional[str]]:
        """Execute bounded HTTP GET with retries on transient errors.
        Returns (payload, retry_count, status_flag, error_code, sanitized_error).
        """
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
            "X-API-Key": api_key,
        }
        attempts = 1 + self.max_retries
        retries_done = 0

        client_kwargs: Dict[str, Any] = {"timeout": self.timeout_seconds}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        with httpx.Client(**client_kwargs) as client:
            for attempt in range(attempts):
                try:
                    response = client.get(url, params=params, headers=headers)
                    if response.status_code in _RETRYABLE_STATUS_CODES:
                        if attempt < self.max_retries:
                            retries_done += 1
                            delay = self.backoff_seconds * (2 ** attempt)
                            if delay > 0:
                                self._sleep(delay)
                            continue
                        return (
                            None,
                            retries_done,
                            "SOURCE_UNAVAILABLE",
                            f"HTTP_{response.status_code}",
                            sanitize_log_message(f"Tracking source returned HTTP {response.status_code}"),
                        )

                    if response.status_code >= 400:
                        return (
                            None,
                            retries_done,
                            "SOURCE_UNAVAILABLE",
                            f"HTTP_{response.status_code}",
                            sanitize_log_message(f"Tracking source rejected request with HTTP {response.status_code}"),
                        )

                    data = response.json()
                    if not isinstance(data, dict):
                        return (
                            None,
                            retries_done,
                            "INVALID_RESPONSE",
                            "MALFORMED_TRACKING_PAYLOAD",
                            "External tracking response JSON must be an object",
                        )
                    return data, retries_done, None, None, None

                except httpx.TimeoutException as exc:
                    if attempt < self.max_retries:
                        retries_done += 1
                        delay = self.backoff_seconds * (2 ** attempt)
                        if delay > 0:
                            self._sleep(delay)
                        continue
                    safe_err = sanitize_log_message(f"External tracking timeout after {retries_done + 1} attempts: {exc}")
                    logger.warning(safe_err)
                    return None, retries_done, "TIMEOUT", "TRACKING_TIMEOUT", safe_err

                except httpx.TransportError as exc:
                    if attempt < self.max_retries:
                        retries_done += 1
                        delay = self.backoff_seconds * (2 ** attempt)
                        if delay > 0:
                            self._sleep(delay)
                        continue
                    safe_err = sanitize_log_message(f"External tracking transport failure: {exc}")
                    logger.warning(safe_err)
                    return None, retries_done, "SOURCE_UNAVAILABLE", "TRACKING_TRANSPORT_ERROR", safe_err

                except ValueError as exc:
                    safe_err = sanitize_log_message(f"Malformed JSON from tracking source: {exc}")
                    logger.warning(safe_err)
                    return None, retries_done, "INVALID_RESPONSE", "MALFORMED_TRACKING_JSON", safe_err

        return None, retries_done, "SOURCE_UNAVAILABLE", "TRACKING_UNAVAILABLE", "Tracking source unavailable"

    def fetch_vessel_tracking(
        self,
        tracking_ref: str,
        *,
        carrier_name: Optional[str] = None,
        imo_number: Optional[str] = None,
        pod_port_code: Optional[str] = None,
    ) -> ExternalTrackingResult:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if not self.base_url or not self.api_key:
            return ExternalTrackingResult(
                ok=False,
                status="UNCONFIGURED",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=tracking_ref,
                synced_at=now,
                error_code="LIVE_TRACKING_UNCONFIGURED",
                error_message="Live external tracking endpoint or API key is not configured in env.",
            )

        params = {k: v for k, v in {
            "ref": tracking_ref,
            "carrier": carrier_name,
            "imo": imo_number,
            "pod": pod_port_code,
        }.items() if v}

        payload, retries, err_status, err_code, err_msg = self._get_json(
            f"{self.base_url}/vessel-tracking",
            api_key=self.api_key,
            params=params,
        )
        if err_status is not None or payload is None:
            return ExternalTrackingResult(
                ok=False,
                status=err_status or "SOURCE_UNAVAILABLE",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=tracking_ref,
                synced_at=now,
                retry_count=retries,
                error_code=err_code,
                error_message=err_msg,
            )

        try:
            eta_raw = payload.get("eta") or payload.get("estimated_arrival")
            eta_dt = _parse_iso_datetime(eta_raw) if eta_raw is not None else None
            location = payload.get("current_location") or payload.get("location")
            milestone = payload.get("milestone") or payload.get("status")
            if eta_dt is None and not location and not milestone:
                raise ValueError("Missing eta/location/milestone fields in live tracking response")

            raw_events = payload.get("events") if isinstance(payload.get("events"), list) else []
            return ExternalTrackingResult(
                ok=True,
                status="OK",
                source_mode="LIVE",
                source_name=str(payload.get("source") or "CARRIER_API_LIVE"),
                tracking_ref=tracking_ref,
                synced_at=now,
                eta=eta_dt,
                current_location=str(location) if location is not None else None,
                latest_move=str(payload["latest_move"]) if payload.get("latest_move") is not None else None,
                milestone=str(milestone) if milestone is not None else None,
                is_arrived=bool(payload.get("is_arrived", False)),
                latitude=float(payload["latitude"]) if payload.get("latitude") is not None else None,
                longitude=float(payload["longitude"]) if payload.get("longitude") is not None else None,
                speed_knots=float(payload["speed_knots"]) if payload.get("speed_knots") is not None else None,
                retry_count=retries,
                raw_events=[e for e in raw_events if isinstance(e, dict)],
            )
        except (ValueError, TypeError, KeyError) as exc:
            safe_err = sanitize_log_message(f"Invalid vessel tracking payload schema: {exc}")
            logger.warning(safe_err)
            return ExternalTrackingResult(
                ok=False,
                status="INVALID_RESPONSE",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=tracking_ref,
                synced_at=now,
                retry_count=retries,
                error_code="INVALID_TRACKING_SCHEMA",
                error_message=safe_err,
            )

    def fetch_container_tracking(
        self,
        container_number: str,
        *,
        carrier_name: Optional[str] = None,
        bl_number: Optional[str] = None,
    ) -> ExternalTrackingResult:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if not self.base_url or not self.api_key:
            return ExternalTrackingResult(
                ok=False,
                status="UNCONFIGURED",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=container_number,
                synced_at=now,
                error_code="LIVE_TRACKING_UNCONFIGURED",
                error_message="Live external container tracking endpoint or API key is not configured in env.",
            )

        params = {k: v for k, v in {
            "container_number": container_number,
            "carrier": carrier_name,
            "bl_number": bl_number,
        }.items() if v}

        payload, retries, err_status, err_code, err_msg = self._get_json(
            f"{self.base_url}/container-tracking",
            api_key=self.api_key,
            params=params,
        )
        if err_status is not None or payload is None:
            return ExternalTrackingResult(
                ok=False,
                status=err_status or "SOURCE_UNAVAILABLE",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=container_number,
                synced_at=now,
                retry_count=retries,
                error_code=err_code,
                error_message=err_msg,
            )

        try:
            discharge_dt = _parse_iso_date(payload.get("discharge_date"))
            gate_out_dt = _parse_iso_date(payload.get("gate_out_date"))
            empty_ret_dt = _parse_iso_date(payload.get("empty_returned_date"))
            container_status = payload.get("container_status") or payload.get("status")
            if container_status is None and discharge_dt is None and gate_out_dt is None and empty_ret_dt is None:
                raise ValueError("Missing container status/milestone dates in live container payload")

            return ExternalTrackingResult(
                ok=True,
                status="OK",
                source_mode="LIVE",
                source_name=str(payload.get("source") or "CARRIER_API_LIVE"),
                tracking_ref=container_number,
                synced_at=now,
                current_location=str(payload["location"]) if payload.get("location") else None,
                latest_move=str(payload["latest_move"]) if payload.get("latest_move") else None,
                container_status=str(container_status) if container_status else None,
                discharge_date=discharge_dt,
                gate_out_date=gate_out_dt,
                empty_returned_date=empty_ret_dt,
                retry_count=retries,
            )
        except (ValueError, TypeError, KeyError) as exc:
            safe_err = sanitize_log_message(f"Invalid container tracking payload schema: {exc}")
            logger.warning(safe_err)
            return ExternalTrackingResult(
                ok=False,
                status="INVALID_RESPONSE",
                source_mode="LIVE",
                source_name="CARRIER_API_LIVE",
                tracking_ref=container_number,
                synced_at=now,
                retry_count=retries,
                error_code="INVALID_TRACKING_SCHEMA",
                error_message=safe_err,
            )

    def fetch_nafeza_bank_link_confirmation(
        self,
        *,
        import_file_code: str,
        acid_number: Optional[str] = None,
    ) -> Optional[NafezaBankLinkEventMessage]:
        if not self.nafeza_url or not self.nafeza_api_key:
            return None

        params = {k: v for k, v in {
            "import_file_code": import_file_code,
            "acid_number": acid_number,
        }.items() if v}

        payload, _, err_status, _, err_msg = self._get_json(
            f"{self.nafeza_url}/bank-link/status",
            api_key=self.nafeza_api_key,
            params=params,
        )
        if err_status is not None or payload is None:
            logger.warning(sanitize_log_message(f"Nafeza bank-link poll degraded: {err_status} {err_msg or ''}"))
            return None

        if not payload.get("accepted"):
            return None

        accepted_raw = payload.get("accepted_at")
        accepted_at = _parse_iso_datetime(accepted_raw) if accepted_raw else datetime.now(timezone.utc)
        ref = str(payload.get("external_message_ref") or payload.get("reference") or "").strip()
        if not ref:
            return None

        return NafezaBankLinkEventMessage(
            import_file_code=import_file_code,
            external_message_ref=ref,
            accepted_at=accepted_at,
            source=str(payload.get("source") or "NAFEZA_MTS"),
            bank_code=payload.get("bank_code"),
            bank_name=payload.get("bank_name"),
            mts_certificate_number=payload.get("mts_certificate_number"),
            integration_mode="LIVE",
            is_simulated=False,
            raw_status=str(payload.get("status") or "LINKED_TO_BANK"),
        )


def get_external_tracking_client(
    db=None,
    mode: Optional[str] = None,
    *,
    transport: Optional[httpx.BaseTransport] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> ExternalTrackingInterface:
    """Factory returning MockExternalTrackingClient by default or LiveHttpExternalTrackingClient when configured."""
    resolved = get_external_tracking_mode(db=db, explicit_mode=mode)
    if resolved == "LIVE":
        return LiveHttpExternalTrackingClient(transport=transport, sleep_fn=sleep_fn)
    return MockExternalTrackingClient()


class NafezaIntegrationClient:
    """
    Official Nafeza (MTS - National Single Window for Egyptian Foreign Trade) Client.
    Supports ACID Application, Customs Declaration (Form 46) Polling, and Webhook Receiver.
    """

    def __init__(self, mode: Optional[str] = None, api_key: Optional[str] = None):
        # Mode comes from settings (NAFEZA_INTEGRATION_MODE); ``mode`` is an override for code/tests only.
        self.integration_mode = select_integration_mode(IntegrationProvider.NAFEZA, mode)
        self.mode = self.integration_mode.value
        self.api_key = api_key or os.getenv("NAFEZA_API_KEY")
        self.signer = PKISignerService(mode=mode)

    def request_acid_number(
        self,
        importer_id: str,
        exporter_id: str,
        exporter_country_code: str,
        tariff_hs_codes: list[str],
        invoice_value_usd: float,
    ) -> Dict[str, Any]:
        """
        Submits ACID Request to Nafeza Gate (simulated in MOCK mode; refused in the production build).
        """
        ensure_mode_allowed(IntegrationProvider.NAFEZA, self.integration_mode)
        payload = {
            "importer_id": importer_id,
            "exporter_id": exporter_id,
            "exporter_country_code": exporter_country_code,
            "tariff_hs_codes": tariff_hs_codes,
            "invoice_value_usd": invoice_value_usd,
            "requested_at": datetime.now(timezone.utc).isoformat(),
        }

        pki_sig = self.signer.sign_payload(payload)
        is_mock = (self.mode == "MOCK" or is_cargox_mock_mode())
        if not is_mock:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Production Nafeza MTS ACID gateway is not connected/configured; "
                    "local fake ACID generation is refused fail-closed in PRODUCTION mode."
                ),
            )

        # Generate ACID code (simulation mode only)
        random_acid = f"{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        validity_end = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%d")

        return {
            "status": "APPROVED",
            "acid_number": random_acid,
            "issue_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "expiry_date": validity_end,
            "nafeza_reference_id": f"NAF-REQ-{uuid.uuid4().hex[:8].upper()}",
            "pki_signature": pki_sig,
            **simulation_flags(self.integration_mode),
            "message": "SIMULATED ACID number - nothing was sent to Nafeza.",
        }

    def verify_webhook_signature(
        self,
        webhook_body: str,
        signature_header: str,
        is_mock_request: bool = False,
    ):
        """
        Verifies HMAC signature on incoming Nafeza webhook payloads with constant-time comparison.
        Never accepts arbitrary headers based on length.
        """
        from modules.cargox.nafeza_client import verify_nafeza_webhook
        return verify_nafeza_webhook(
            webhook_body=webhook_body,
            signature_header=signature_header,
            is_mock_request=is_mock_request,
            mode=self.mode,
        )

    # =========================================================================
    # INT-NAFEZA-008: Tariff Parse & Sync + Customs Exchange Rates
    # =========================================================================

    def parse_and_sync_tariff(self, db, raw_text: str):
        """
        Parses raw text copied from the Egyptian Nafeza portal, extracts
        HS Code, Description, Taxes (Duty, VAT, Schedule, Dev Fee, Import Fee),
        and Preferential Agreements, and saves/updates them in the database.
        """
        from modules.customs_tariff.nafeza_text_parser import parse_nafeza_tariff_text
        from modules.customs_tariff import repository as tariff_repo
        from modules.customs_tariff.service import create_tariff_service, create_preferential_agreement_service
        from modules.customs_tariff.schemas import CustomsTariffUpdate
        from .schemas import NafezaTariffSyncResponse

        tariff_create, agreements_create = parse_nafeza_tariff_text(raw_text)

        # Check if tariff exists
        existing_tariff = tariff_repo.get_tariff_by_hs_code(db, tariff_create.hs_code)
        if existing_tariff:
            # Update existing
            update_data = {
                "hs_description": tariff_create.hs_description,
                "customs_duty_rate": tariff_create.customs_duty_rate,
                "vat_rate": tariff_create.vat_rate,
                "schedule_tax_rate": tariff_create.schedule_tax_rate,
                "development_fee_rate": tariff_create.development_fee_rate,
                "import_fee_rate": tariff_create.import_fee_rate,
                "requires_inspection": tariff_create.requires_inspection,
                "regulatory_authority": tariff_create.regulatory_authority,
                "prior_approval_note": tariff_create.prior_approval_note,
                "has_anti_dumping_risk": tariff_create.has_anti_dumping_risk,
                "anti_dumping_notes": tariff_create.anti_dumping_notes,
                "source_url": tariff_create.source_url,
            }
            tariff_record = tariff_repo.update_tariff(db, existing_tariff.tariff_id, update_data)
            # BE67-T11: the repository only flushes; this sync owns the transaction.
            db.commit()
            db.refresh(tariff_record)
        else:
            tariff_record = create_tariff_service(db, tariff_create)

        if getattr(tariff_record, "has_anti_dumping_risk", False):
            from modules.experience_guide.service import ExperienceGuideService
            ExperienceGuideService(db).sync_anti_dumping_guide_entry(
                tariff_record.hs_code,
                tariff_record.hs_description,
                tariff_record.anti_dumping_notes,
            )

        # Sync agreements
        synced_agreements = []
        for ag in agreements_create:
            # Check duplicate agreement for this HS code
            existing_ags = tariff_repo.get_agreements_by_hs_code(db, tariff_create.hs_code)
            match = [a for a in existing_ags if a.agreement_name == ag.agreement_name]
            if not match:
                new_ag = create_preferential_agreement_service(db, ag)
                synced_agreements.append({
                    "agreement_name": new_ag.agreement_name,
                    "reduction_type": new_ag.reduction_type,
                    "preferential_duty_rate": float(new_ag.preferential_duty_rate or 0.0),
                    "publication_notice": new_ag.publication_notice,
                })
            else:
                synced_agreements.append({
                    "agreement_name": match[0].agreement_name,
                    "reduction_type": match[0].reduction_type,
                    "preferential_duty_rate": float(match[0].preferential_duty_rate or 0.0),
                    "publication_notice": match[0].publication_notice,
                })

        return NafezaTariffSyncResponse(
            hs_code=tariff_record.hs_code,
            hs_description=tariff_record.hs_description,
            customs_duty_rate=float(tariff_record.customs_duty_rate or 0.0),
            vat_rate=float(tariff_record.vat_rate or 0.0),
            schedule_tax_rate=float(tariff_record.schedule_tax_rate or 0.0),
            development_fee_rate=float(tariff_record.development_fee_rate or 0.0),
            import_fee_rate=float(tariff_record.import_fee_rate or 0.0),
            requires_inspection=bool(tariff_record.requires_inspection),
            regulatory_authority=tariff_record.regulatory_authority,
            agreements_count=len(synced_agreements),
            agreements_summary=synced_agreements,
            message="تم تحليل وتحديث البند الجمركي والاتفاقيات التفضيلية والرسوم بنجاح من منظومة نافذة.",
        )

    def lookup_tariff_by_hs_code(self, db, hs_code: str):
        """Fetches live/synced tariff details for a given HS code."""
        from modules.customs_tariff import repository as tariff_repo
        from .schemas import NafezaTariffSyncResponse
        from fastapi import HTTPException

        clean_hs = hs_code.replace(".", "").strip()
        tariff = tariff_repo.get_tariff_by_hs_code(db, clean_hs)
        if not tariff:
            raise HTTPException(status_code=404, detail=f"بند التعريفة الجمركية #{hs_code} غير مسجل في النظام.")

        agreements = tariff_repo.get_agreements_by_hs_code(db, clean_hs)

        ag_summary = [
            {
                "agreement_name": a.agreement_name,
                "reduction_type": a.reduction_type,
                "preferential_duty_rate": float(a.preferential_duty_rate or 0.0),
                "publication_notice": a.publication_notice,
            }
            for a in agreements
        ]

        return NafezaTariffSyncResponse(
            hs_code=tariff.hs_code,
            hs_description=tariff.hs_description,
            customs_duty_rate=float(tariff.customs_duty_rate or 0.0),
            vat_rate=float(tariff.vat_rate or 0.0),
            schedule_tax_rate=float(tariff.schedule_tax_rate or 0.0),
            development_fee_rate=float(tariff.development_fee_rate or 0.0),
            import_fee_rate=float(tariff.import_fee_rate or 0.0),
            requires_inspection=bool(tariff.requires_inspection),
            regulatory_authority=tariff.regulatory_authority,
            agreements_count=len(ag_summary),
            agreements_summary=ag_summary,
            message="تم استرجاع بيانات التعريفة الجمركية والاتفاقيات بنجاح.",
        )

    def sync_official_customs_exchange_rates(self, db, rates_override: Optional[Dict[str, float]] = None):
        """
        Syncs official Egyptian Customs foreign exchange rates (سعر الصرف الجمركي الرسمي).
        Updates exchange_rates and currencies in DB without fabricating fallback rates.
        """
        import math
        from datetime import date
        from decimal import Decimal
        from fastapi import HTTPException, status
        from modules.currencies.model import Currency, ExchangeRate
        from modules.currencies.service import clear_currency_cache
        from .schemas import CustomsExchangeRateSyncResponse, CustomsExchangeRateItem

        if not rates_override:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Live Nafeza customs exchange rate sync is not configured and no explicit "
                    "rates_override payload was provided. Refusing to seed hard-coded fallback rates."
                ),
            )

        validated_rates: Dict[str, float] = {}
        for raw_code, raw_val in rates_override.items():
            code = str(raw_code or "").strip().upper()
            if isinstance(raw_val, bool):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid customs exchange rate for '{code}': boolean {raw_val!r} is not allowed.",
                )
            try:
                rate_val = float(raw_val)
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid customs exchange rate for '{code}': {raw_val!r}.",
                ) from exc
            if not code or not math.isfinite(rate_val) or rate_val <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Customs exchange rate for '{code}' must be a positive finite number (got {raw_val!r}).",
                )
            validated_rates[code] = rate_val

        today = date.today()
        items: list[CustomsExchangeRateItem] = []

        for code, rate_val in validated_rates.items():
            curr = db.query(Currency).filter(Currency.currency_code == code, Currency.is_active == True).first()
            if not curr:
                # Create currency if missing
                curr = Currency(
                    currency_code=code,
                    currency_name=f"{code} Currency",
                    currency_symbol=code,
                )
                db.add(curr)
                db.commit()
                db.refresh(curr)

            # Get previous rate
            prev_rate = db.query(ExchangeRate).filter(
                ExchangeRate.currency_id == curr.currency_id,
                ExchangeRate.is_active == True,
            ).order_by(ExchangeRate.effective_date.desc(), ExchangeRate.rate_id.desc()).first()

            prev_val = float(prev_rate.customs_rate) if prev_rate else None
            # Preserve existing commercial_rate; never fabricate a synthetic spread.
            commercial_rate_dec = prev_rate.commercial_rate if prev_rate is not None else Decimal(str(rate_val))

            # Deactivate existing active rows for (currency_id, today) before inserting the new official rate.
            db.query(ExchangeRate).filter(
                ExchangeRate.currency_id == curr.currency_id,
                ExchangeRate.effective_date == today,
                ExchangeRate.is_active == True,
            ).update({"is_active": False, "version": ExchangeRate.version + 1}, synchronize_session=False)

            rate_entry = ExchangeRate(
                currency_id=curr.currency_id,
                commercial_rate=commercial_rate_dec,
                customs_rate=Decimal(str(rate_val)),
                effective_date=today,
                is_active=True,
                created_by="NAFEZA_SYNC",
            )
            db.add(rate_entry)
            db.commit()

            items.append(
                CustomsExchangeRateItem(
                    currency_code=curr.currency_code,
                    currency_name=curr.currency_name,
                    exchange_rate=rate_val,
                    previous_rate=prev_val,
                    effective_date=today.isoformat(),
                    source="مصلحة الجمارك المصرية",
                )
            )

        clear_currency_cache()

        return CustomsExchangeRateSyncResponse(
            status="SUCCESS",
            synced_count=len(items),
            rates=items,
            announcement_date=today.isoformat(),
            message="تمت مزامنة أسعار الصرف الجمركية الرسمية وتحديث جدول العملات بنجاح.",
        )

    def get_latest_customs_exchange_rates(self, db):
        """Returns latest official customs exchange rates for active currencies."""
        from modules.currencies.model import Currency, ExchangeRate
        from .schemas import CustomsExchangeRateItem

        currencies = db.query(Currency).filter(Currency.is_active == True, Currency.is_base_currency == False).all()
        result = []

        for curr in currencies:
            latest_rate = db.query(ExchangeRate).filter(
                ExchangeRate.currency_id == curr.currency_id,
                ExchangeRate.is_active == True,
            ).order_by(ExchangeRate.effective_date.desc()).first()

            if latest_rate:
                result.append(
                    CustomsExchangeRateItem(
                        currency_code=curr.currency_code,
                        currency_name=curr.currency_name,
                        exchange_rate=float(latest_rate.customs_rate),
                        effective_date=latest_rate.effective_date.isoformat(),
                        source="مصلحة الجمارك المصرية",
                    )
                )

        return result

