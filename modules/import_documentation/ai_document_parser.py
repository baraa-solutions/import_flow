"""
AI & Heuristic Smart Document Parsing & Cross-Document Matching Engine
Unified Facade Coordinator for Egyptian Import Operations, Bills of Lading (B/L),
Commercial Invoices, Packing Lists, and Origin/Inspection Certificates.
"""

import contextvars
import os
from typing import Any, Optional

from modules.common.system_parameters import is_external_llm_parsing_enabled
from modules.import_documentation import ai_bl_parser as _ai_bl_parser
from modules.import_documentation import ai_parser_core as _ai_parser_core
from modules.import_documentation.ai_parser_core import *
from modules.import_documentation.ai_bl_parser import *
from modules.import_documentation.ai_commercial_doc_parser import *
from modules.import_documentation.ai_certificate_parser import *
from modules.import_documentation.ai_reconciliation_matcher import *

_active_gate_db: contextvars.ContextVar[Optional[Any]] = contextvars.ContextVar(
    "import_doc_llm_gate_db", default=None
)


def _call_gemini_api(
    raw_text: str, api_key: str, document_kind: str = "Bill of Lading"
) -> Optional[dict]:
    if not is_external_llm_parsing_enabled(_active_gate_db.get()):
        logger.debug(
            "External LLM call blocked by policy (EXTERNAL_LLM_PARSING_ENABLED=false) for provider=Gemini."
        )
        return None
    logger.info(
        "External LLM call dispatched: provider=%s, document_kind=%s, chars_sent=%d",
        "Gemini",
        document_kind,
        len(raw_text) if raw_text else 0,
    )
    return _ai_parser_core._call_gemini_api(raw_text, api_key)


def _call_anthropic_api(
    raw_text: str, api_key: str, document_kind: str = "Bill of Lading"
) -> Optional[dict]:
    if not is_external_llm_parsing_enabled(_active_gate_db.get()):
        logger.debug(
            "External LLM call blocked by policy (EXTERNAL_LLM_PARSING_ENABLED=false) for provider=Anthropic."
        )
        return None
    logger.info(
        "External LLM call dispatched: provider=%s, document_kind=%s, chars_sent=%d",
        "Anthropic",
        document_kind,
        len(raw_text) if raw_text else 0,
    )
    return _ai_parser_core._call_anthropic_api(raw_text, api_key)


def _call_openai_api(
    raw_text: str, api_key: str, document_kind: str = "Bill of Lading"
) -> Optional[dict]:
    if not is_external_llm_parsing_enabled(_active_gate_db.get()):
        logger.debug(
            "External LLM call blocked by policy (EXTERNAL_LLM_PARSING_ENABLED=false) for provider=OpenAI."
        )
        return None
    logger.info(
        "External LLM call dispatched: provider=%s, document_kind=%s, chars_sent=%d",
        "OpenAI",
        document_kind,
        len(raw_text) if raw_text else 0,
    )
    return _ai_parser_core._call_openai_api(raw_text, api_key)


def extract_draft_bl_with_ai(
    raw_text: str, spatial_boxes: Optional[dict] = None, db: Optional[Any] = None
) -> dict:
    """
    Extracts structured Bill of Lading data using AI LLM with strict fallback to
    multi-carrier heuristic parsing (MSC, Maersk, CMA CGM, Hapag-Lloyd, Cosco, etc.).
    External LLM calls are gated behind EXTERNAL_LLM_PARSING_ENABLED (default: False).
    """
    if not raw_text or not raw_text.strip():
        return {}

    effective_db = db if db is not None else _active_gate_db.get()
    llm_enabled = is_external_llm_parsing_enabled(effective_db)
    extracted = None

    if llm_enabled:
        gemini_key = os.environ.get("GEMINI_API_KEY")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        openai_key = os.environ.get("OPENAI_API_KEY")

        token = _active_gate_db.set(effective_db)
        try:
            if gemini_key:
                extracted = _call_gemini_api(raw_text, gemini_key)
            elif anthropic_key:
                extracted = _call_anthropic_api(raw_text, anthropic_key)
            elif openai_key:
                extracted = _call_openai_api(raw_text, openai_key)
        finally:
            _active_gate_db.reset(token)
    else:
        logger.debug(
            "External LLM document parsing is disabled by policy (EXTERNAL_LLM_PARSING_ENABLED=false)."
        )

    heuristic_data = _ai_bl_parser._heuristic_multi_carrier_extractor(raw_text, spatial_boxes)
    if not extracted:
        extracted = heuristic_data
    else:
        for k, v in heuristic_data.items():
            if k not in extracted or extracted[k] is None or str(extracted[k]).strip() == "":
                extracted[k] = v

    guardrails = _ai_bl_parser.validate_extraction_safety_and_confidence(extracted)
    extracted["_guardrails"] = guardrails
    return extracted


# Dynamic __all__ export to preserve 100% backward compatibility for all imports
__all__ = [name for name in globals() if not name.startswith('__')]
