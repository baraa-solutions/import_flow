"""
Arabic RapidOCR Engine for ImportFlow ERP.
modules/import_documentation/arabic_ocr_engine.py

Backwards-compatibility facade delegating to the unified modules.common.ocr_engine wrapper.
Preserves module globals and signatures expected by test suites and callers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path

import modules.common.ocr_engine as ocr_engine
from modules.common.ocr_engine import (
    ARABIC_OCR_MODELS_BUNDLE_SUBDIR,
    REC_MODEL_FILENAME,
    REC_KEYS_FILENAME,
    resolve_arabic_models_dir,
    arabic_rec_model_present,
    build_rapidocr_engine,
    _build_legacy_arabic_engine,
    normalize_ocr_text,
    process_image_boxes_to_lines,
    extract_arabic_ocr_text,
)

logger = logging.getLogger(__name__)

MODELS_DIR = resolve_arabic_models_dir()
REC_MODEL_PATH = MODELS_DIR / REC_MODEL_FILENAME
REC_KEYS_PATH = MODELS_DIR / REC_KEYS_FILENAME

# Module-level singletons preserved for backwards compatibility and monkeypatching fixtures
_arabic_ocr_engine: Optional[Any] = None
_arabic_rec_loaded: bool = False


def arabic_rec_model_loaded() -> bool:
    """True once the singleton engine was built with the Arabic recognizer."""
    return _arabic_rec_loaded or ocr_engine.arabic_rec_model_loaded()


def get_arabic_ocr_engine() -> Any:
    """Returns singleton instance of RapidOCR engine."""
    global _arabic_ocr_engine, _arabic_rec_loaded
    if _arabic_ocr_engine is not None:
        return _arabic_ocr_engine

    try:
        _arabic_ocr_engine, _arabic_rec_loaded = build_rapidocr_engine()
    except Exception as e:
        logger.warning("Failed to build RapidOCR engine: %s", e)
        try:
            from rapidocr_onnxruntime import RapidOCR
            _arabic_ocr_engine = RapidOCR()
            _arabic_rec_loaded = False
        except Exception:
            _arabic_ocr_engine = None
            _arabic_rec_loaded = False

    return _arabic_ocr_engine


__all__ = [
    "ARABIC_OCR_MODELS_BUNDLE_SUBDIR",
    "REC_MODEL_FILENAME",
    "REC_KEYS_FILENAME",
    "MODELS_DIR",
    "REC_MODEL_PATH",
    "REC_KEYS_PATH",
    "resolve_arabic_models_dir",
    "arabic_rec_model_present",
    "arabic_rec_model_loaded",
    "build_rapidocr_engine",
    "_build_legacy_arabic_engine",
    "get_arabic_ocr_engine",
    "normalize_ocr_text",
    "process_image_boxes_to_lines",
    "extract_arabic_ocr_text",
    "_arabic_ocr_engine",
    "_arabic_rec_loaded",
]
