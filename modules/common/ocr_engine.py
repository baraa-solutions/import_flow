"""
Central OCR Engine Wrapper for ImportFlow ERP
modules/common/ocr_engine.py

Unified RapidOCR execution wrapper, spatial line grouping, and RTL text normalization.
Consolidates duplicated OCR pipelines across import_documentation and smart_document_upload.
"""

from __future__ import annotations

import io
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

ARABIC_OCR_MODELS_BUNDLE_SUBDIR = "modules/import_documentation/models/arabic_ocr"
REC_MODEL_FILENAME = "rec.onnx"
REC_KEYS_FILENAME = "dict.txt"


def resolve_arabic_models_dir() -> Path:
    """Folder holding the Arabic rec model: PyInstaller bundle root (_MEIPASS) when frozen, else source tree."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and bundle_root:
        return Path(bundle_root).joinpath(*ARABIC_OCR_MODELS_BUNDLE_SUBDIR.split("/"))
    # Resolve relative to project root
    project_root = Path(__file__).resolve().parents[2]
    candidate = project_root / ARABIC_OCR_MODELS_BUNDLE_SUBDIR
    if candidate.is_dir():
        return candidate
    return Path(__file__).resolve().parent.parent / "import_documentation" / "models" / "arabic_ocr"


def arabic_rec_model_present(models_dir: Optional[Path] = None) -> bool:
    folder = models_dir or resolve_arabic_models_dir()
    return (folder / REC_MODEL_FILENAME).is_file() and (folder / REC_KEYS_FILENAME).is_file()


# Lazy-loaded singleton engine
_shared_ocr_engine: Optional[Any] = None
_arabic_rec_loaded: bool = False


def arabic_rec_model_loaded() -> bool:
    """True once the singleton engine was built with the Arabic recognizer."""
    return _arabic_rec_loaded


def _build_legacy_arabic_engine(rec_model: Path, rec_keys: Path) -> Any:
    """rapidocr_onnxruntime < 1.3 fallback."""
    from rapidocr_onnxruntime import RapidOCR
    from rapidocr_onnxruntime.rapid_ocr_api import root_dir, read_yaml, concat_model_path
    from rapidocr_onnxruntime.ch_ppocr_v3_rec.text_recognize import TextRecognizer

    config = concat_model_path(read_yaml(str(root_dir / "config.yaml")))
    config["Rec"]["model_path"] = str(rec_model)
    config["Rec"]["keys_path"] = str(rec_keys)
    engine = RapidOCR()
    engine.text_recognizer = TextRecognizer(config["Rec"])
    return engine


def build_rapidocr_engine(models_dir: Optional[Path] = None) -> Tuple[Any, bool]:
    """Builds a RapidOCR engine, configuring the Arabic recognizer if model files exist."""
    from rapidocr_onnxruntime import RapidOCR

    folder = models_dir or resolve_arabic_models_dir()
    if not arabic_rec_model_present(folder):
        logger.warning("Arabic OCR model files not found at %s. Using default RapidOCR recognizer.", folder)
        return RapidOCR(), False

    rec_model = folder / REC_MODEL_FILENAME
    rec_keys = folder / REC_KEYS_FILENAME
    try:
        return RapidOCR(rec_model_path=str(rec_model), rec_keys_path=str(rec_keys)), True
    except (TypeError, AssertionError):
        try:
            import modules.import_documentation.arabic_ocr_engine as aoe
            legacy_fn = getattr(aoe, "_build_legacy_arabic_engine", _build_legacy_arabic_engine)
        except Exception:
            legacy_fn = _build_legacy_arabic_engine
        return legacy_fn(rec_model, rec_keys), True


def get_shared_ocr_engine() -> Optional[Any]:
    """Returns singleton instance of RapidOCR engine (or None if rapidocr_onnxruntime is not installed)."""
    global _shared_ocr_engine, _arabic_rec_loaded
    if _shared_ocr_engine is not None:
        return _shared_ocr_engine

    try:
        _shared_ocr_engine, _arabic_rec_loaded = build_rapidocr_engine()
        if _arabic_rec_loaded:
            logger.info("Shared OCR engine initialized with Arabic model.")
    except Exception as e:
        logger.warning("Failed to initialize Arabic RapidOCR: %s. Falling back to default.", e)
        _arabic_rec_loaded = False
        try:
            from rapidocr_onnxruntime import RapidOCR
            _shared_ocr_engine = RapidOCR()
        except Exception:
            _shared_ocr_engine = None

    return _shared_ocr_engine


def normalize_ocr_text(text: str) -> str:
    """
    Normalizes common OCR digit, currency, and punctuation errors:
    - Currency prefixes: 5GP, 2GP, 5G2, GP, EGp -> EGP
    - European/OCR double-dot prices: 1.250.00 -> 1,250.00
    - Disjoint comma numbers: 4, 750.00 -> 4,750.00
    - Disjoint dot numbers: 8. 200.00 -> 8,200.00
    - Truncated ACID prefix: CID / AID -> ACID
    """
    if not text:
        return ""

    t = text.strip()
    t = re.sub(r"\b(?:[52sS]\s*G[P2]|5G2|GP|EG[P2]|egp)\b", "EGP", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d{1,3})\.(\d{3})\.(\d{2})\b", r"\1,\2.\3", t)
    t = re.sub(r"\b(\d{1,3}),\s+(\d{3}(?:\.\d{2})?)\b", r"\1,\2", t)
    t = re.sub(r"\b(\d{1,3})\.\s+(\d{3}(?:\.\d{2})?)\b", r"\1,\2", t)
    if t.upper() in ("CID", "AID", "AGID"):
        t = "ACID"
    return t


def process_image_boxes_to_lines(
    ocr_results: List[Any],
    y_threshold: float = 35.0,
    two_column_table: bool = True,
) -> List[str]:
    """
    Groups 2D OCR bounding boxes into logical document lines.
    In Arabic 2-column quotation rate cards:
      - Arabic descriptions are on the right (higher x coordinates).
      - Price numbers and currency tokens are on the left (lower x coordinates).
    Pairs descriptions with prices into structured lines: '[Description] : [Price]'.
    """
    if not ocr_results:
        return []

    try:
        import bidi.algorithm as bidi
        has_bidi = True
    except ImportError:
        has_bidi = False

    items = []
    for item in ocr_results:
        box, txt, conf = item
        raw_str = str(txt).strip()
        if not raw_str:
            continue

        txt_disp = bidi.get_display(raw_str).strip() if has_bidi else raw_str
        cleaned_txt = normalize_ocr_text(txt_disp)

        xs = [pt[0] for pt in box]
        ys = [pt[1] for pt in box]
        y_center = sum(ys) / 4.0

        items.append({
            "y": y_center,
            "x_min": min(xs),
            "x_max": max(xs),
            "txt": cleaned_txt,
            "conf": conf,
        })

    if not items:
        return []

    items.sort(key=lambda it: it["y"])
    lines: List[str] = []
    current_band: List[Dict[str, Any]] = []
    last_y: Optional[float] = None

    for it in items:
        if last_y is None or abs(it["y"] - last_y) < y_threshold:
            current_band.append(it)
            if last_y is None:
                last_y = it["y"]
            else:
                last_y = (last_y * (len(current_band) - 1) + it["y"]) / len(current_band)
        else:
            if two_column_table:
                current_band.sort(key=lambda b: b["x_min"], reverse=True)
                lines.append(" : ".join(b["txt"] for b in current_band if b["txt"]))
            else:
                current_band.sort(key=lambda b: b["x_min"])
                lines.append(" ".join(b["txt"] for b in current_band if b["txt"]))

            current_band = [it]
            last_y = it["y"]

    if current_band:
        if two_column_table:
            current_band.sort(key=lambda b: b["x_min"], reverse=True)
            lines.append(" : ".join(b["txt"] for b in current_band if b["txt"]))
        else:
            current_band.sort(key=lambda b: b["x_min"])
            lines.append(" ".join(b["txt"] for b in current_band if b["txt"]))

    return lines


def _clamp_image_long_edge(pil_img: Image.Image, max_long_edge_px: Optional[int]) -> Image.Image:
    """Downscale a PIL image proportionally when its long edge exceeds max_long_edge_px."""
    if max_long_edge_px is None or max_long_edge_px <= 0:
        return pil_img
    w_px, h_px = pil_img.size
    long_edge_px = max(w_px, h_px, 1)
    if long_edge_px <= max_long_edge_px:
        return pil_img
    ratio = float(max_long_edge_px) / long_edge_px
    new_size = (max(1, int(round(w_px * ratio))), max(1, int(round(h_px * ratio))))
    return pil_img.resize(new_size)


def extract_arabic_ocr_text(
    filename: str,
    content_bytes: bytes,
    two_column_table: bool = False,
    max_pages: Optional[int] = 8,
    max_long_edge_px: Optional[int] = None,
) -> str:
    """
    Performs full OCR on a document (PDF or Image) using the shared RapidOCR engine.
    Returns cleaned, multi-line structured text suitable for quotation and document extractors.

    Optional ``max_pages`` caps PDF pages processed (default 8 for backwards compatibility;
    ``None`` processes all pages). Optional ``max_long_edge_px`` clamps PDF render scale and
    image dimensions so the longest edge never exceeds that pixel budget.
    """
    engine = get_shared_ocr_engine()
    if engine is None:
        logger.warning("Shared OCR engine is not available.")
        return ""

    lower = filename.lower()
    extracted_lines: List[str] = []
    y_thresh = 35.0 if two_column_table else 15.0

    try:
        if lower.endswith(".pdf"):
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(content_bytes)
            page_limit = len(pdf) if max_pages is None else max(0, int(max_pages))
            num_pages = min(len(pdf), page_limit)
            for i in range(num_pages):
                page = pdf.get_page(i)
                scale = 2.5
                if max_long_edge_px is not None and max_long_edge_px > 0:
                    w_pt, h_pt = page.get_size()
                    long_edge_pt = max(float(w_pt), float(h_pt), 1.0)
                    scale = min(scale, float(max_long_edge_px) / long_edge_pt)
                pil_img = page.render(scale=scale).to_pil()
                pil_img = _clamp_image_long_edge(pil_img, max_long_edge_px)
                img_np = np.array(pil_img)
                ocr_res, _ = engine(img_np)
                if ocr_res:
                    page_lines = process_image_boxes_to_lines(ocr_res, y_threshold=y_thresh, two_column_table=two_column_table)
                    if num_pages > 1:
                        extracted_lines.append(f"--- PAGE {i+1} ---")
                    extracted_lines.extend(page_lines)

        elif lower.endswith((".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp")):
            pil_img = Image.open(io.BytesIO(content_bytes)).convert("RGB")
            pil_img = _clamp_image_long_edge(pil_img, max_long_edge_px)
            img_np = np.array(pil_img)
            ocr_res, _ = engine(img_np)
            if ocr_res:
                lines = process_image_boxes_to_lines(ocr_res, y_threshold=y_thresh, two_column_table=two_column_table)
                extracted_lines.extend(lines)

    except Exception as e:
        logger.warning("extract_arabic_ocr_text failed for '%s': %s", filename, e)

    return "\n".join(extracted_lines)


def ocr_image_with_rapidocr(engine: Any, image: Any, y_threshold: float = 15.0) -> str:
    """Performs RapidOCR on a PIL image using the shared line processor."""
    if engine is None:
        return ""
    img_array = np.array(image.convert("RGB"))
    result, _ = engine(img_array)
    if not result:
        return ""
    return "\n".join(process_image_boxes_to_lines(result, y_threshold=y_threshold, two_column_table=False))
