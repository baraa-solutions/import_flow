import os
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from fastapi import HTTPException, status
from .pki_signer import PKISignerService
from modules.cargox.mock_mode import is_cargox_mock_mode, is_cargox_live_configured


class CargoXIntegrationClient:
    """
    Official CargoX (Blockchain Document Transfer Platform) Client for Egyptian Customs.
    Handles Envelope Creation, Document Attestation, B/L Transfer, and Customs Dispatch.
    """

    def __init__(self, mode: Optional[str] = None, api_token: Optional[str] = None):
        if mode:
            self.mode = mode.strip().upper()  # MOCK, STAGING, PRODUCTION
        else:
            self.mode = "MOCK" if is_cargox_mock_mode() else "PRODUCTION"
        raw_token = api_token if api_token is not None else os.getenv("CARGOX_API_TOKEN")
        self.api_token = (raw_token or "").strip() or None
        self.signer = PKISignerService(mode=self.mode)

    def _ensure_mock_or_fail_closed(self) -> None:
        is_mock = (self.mode == "MOCK" or is_cargox_mock_mode())
        if not is_mock:
            if not self.api_token or not is_cargox_live_configured(api_token=self.api_token):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        f"UNCONFIGURED: CargoX blockchain gateway is not configured for {self.mode} mode "
                        "(CARGOX_API_URL / CARGOX_API_TOKEN missing or placeholder). Operation refused fail-closed."
                    ),
                )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Production CargoX blockchain live transport is not integrated; "
                    "simulated tx hashes and receipts are forbidden in PRODUCTION mode."
                ),
            )

    def create_envelope(
        self,
        acid_number: str,
        importer_company_code: str,
        foreign_exporter_cargox_id: str,
        document_types: List[str],
    ) -> Dict[str, Any]:
        """
        Creates a new CargoX Blockchain Envelope for document transfer.
        """
        self._ensure_mock_or_fail_closed()

        envelope_id = f"CGX-ENV-{uuid.uuid4().hex[:10].upper()}"
        payload = {
            "envelope_id": envelope_id,
            "acid_number": acid_number,
            "importer_code": importer_company_code,
            "exporter_cargox_id": foreign_exporter_cargox_id,
            "document_types": document_types,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        pki_sig = self.signer.sign_payload(payload)

        return {
            "status": "ENVELOPE_CREATED",
            "envelope_id": envelope_id,
            "acid_number": acid_number,
            "blockchain_tx_hash": f"0x{uuid.uuid4().hex}{uuid.uuid4().hex[:16]}",
            "pki_signature": pki_sig,
            "mode": "MOCK",
            "mock": True,
            "is_simulated": True,
            "message": "CargoX Envelope created under SIMULATION MODE.",
        }

    def transfer_envelope_to_customs(
        self,
        envelope_id: str,
        bl_number: str,
    ) -> Dict[str, Any]:
        """
        Transfers CargoX Envelope to Egyptian Customs System (Nafeza).
        """
        self._ensure_mock_or_fail_closed()

        return {
            "status": "TRANSFERRED_TO_EGYPTIAN_CUSTOMS",
            "envelope_id": envelope_id,
            "bl_number": bl_number,
            "transferred_at": datetime.now(timezone.utc).isoformat(),
            "confirmation_receipt": f"CGX-REC-{uuid.uuid4().hex[:8].upper()}",
            "mode": "MOCK",
            "mock": True,
            "is_simulated": True,
            "message": "CargoX Envelope & Bill of Lading transfer simulated in MOCK mode.",
        }
