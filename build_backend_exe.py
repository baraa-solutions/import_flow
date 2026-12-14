"""
Sorour Logistics ERP — Backend PyInstaller Builder
Compiles FastAPI backend into a standalone `backend.exe` executable.
"""
import importlib.util
import os
import sys
import subprocess
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent

# OCR bundle (Universal Entity Extractor reads images / scanned PDFs without a Tesseract install).
# RapidOCR ships its det / cls / rec .onnx models and config.yaml inside the package (no PyInstaller hook exists
# for it, so they are collected explicitly); onnxruntime needs its native libraries. The Arabic recognizer is a
# code-owned model folder resolved at sys._MEIPASS/<ARABIC_OCR_MODELS_SUBDIR> when frozen
# (modules/import_documentation/arabic_ocr_engine.resolve_arabic_models_dir).
OCR_PACKAGES = ("rapidocr_onnxruntime", "onnxruntime", "cv2", "pyclipper", "shapely")
ARABIC_OCR_MODELS_SUBDIR = "modules/import_documentation/models/arabic_ocr"
ARABIC_OCR_MODEL_FILES = ("rec.onnx", "dict.txt")

# Read-only runtime assets required by CargoX invoice/city lookups and Incoterms startup sync.
# Note: version.json is intentionally NOT added to sys._MEIPASS; it ships next to backend.exe via package_production.py.
RUNTIME_BUNDLE_ASSETS = (
    ("modules/cargox/templates/cargox_invoice_template.xlsx", "modules/cargox/templates"),
    ("modules/cargox/templates/cargox_cities_cache.json", "modules/cargox/templates"),
    ("incoterms_data.json", "."),
)


def build_pyinstaller_command() -> List[str]:
    """The full PyInstaller command line (kept separate from the build so tests can inspect it)."""
    hidden_imports = [
        "uvicorn",
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.loops.asyncio",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "uvicorn.lifespan.off",
        "fastapi",
        "fastapi.middleware.cors",
        "starlette",
        "starlette.middleware",
        "starlette.middleware.base",
        "pydantic",
        "pydantic_core",
        "sqlalchemy",
        "sqlalchemy.dialects.sqlite",
        "alembic",
        "sqlite3",
        "multipart",
        "reportlab",
        "openpyxl",
        "pandas",
        "pdfplumber",
        "pypdf",
        "fitz",
        "pymupdf",
        "docx",
        "httpx",
        "requests",
        "anyio",
        "seed",
        "seed_clearance_expenses",
        "main",
        "database.database",
        "database.master_data_sync_service",
        "database.schema_upgrade_service",
        # Startup migrations (update-system-phase2-5-spec.md A.6). alembic/env.py is bundled as data,
        # so PyInstaller cannot see its imports: database.models must be listed explicitly.
        "database.migration_runner",
        "database.models",
        "utils.migration_linter",
        "utils.crypto_utils",
        "utils.db_safety",
        # In-app update (plan §6) and the verified daily backup it relies on (R5, §7)
        "modules.app_update",
        "modules.app_update.model",
        "modules.app_update.schemas",
        "modules.app_update.repository",
        "modules.app_update.service",
        "modules.app_update.validators",
        "modules.app_update.router",
        "scripts",
        "scripts.daily_backup",
        "scripts.db_script_guard",
        "modules.common.concurrency",
        "modules.system_observability.daily_report_service",
        "modules.smart_document_upload.extractors.purchase_order",
        "modules.smart_document_upload.extractors.import_file",
        "modules.smart_document_upload.extractors.cargo_shipping",
        "modules.smart_document_upload.extractors.customs_clearance",
        "modules.smart_document_upload.extractors.customs_broker_quotation",
        "modules.smart_document_upload.extractors.freight_quotation",
        "modules.smart_document_upload.extractors.freight_booking",
        "modules.smart_document_upload.extractors.other_extractors",
        "modules.smart_document_upload.extractors.master_data_entity",
        "modules.smart_document_upload.extractors.base_extractor",
        # OCR (lazy imports inside functions, invisible to PyInstaller's analysis)
        "modules.smart_document_upload.ocr_pipeline",
        "modules.import_documentation.arabic_ocr_engine",
        "bidi",
        "bidi.algorithm",
        "rapidocr_onnxruntime",
        "onnxruntime",
        "cv2",
        "pyclipper",
        "shapely",
    ]

    # Collect all modules
    modules_dir = ROOT_DIR / "modules"
    for item in modules_dir.iterdir():
        if item.is_dir() and not item.name.startswith("__"):
            hidden_imports.extend([
                f"modules.{item.name}",
                f"modules.{item.name}.model",
                f"modules.{item.name}.schemas",
                f"modules.{item.name}.repository",
                f"modules.{item.name}.service",
                f"modules.{item.name}.validators",
                f"modules.{item.name}.router",
            ])

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--noconsole",
        "--name", "backend",
        "--distpath", str(ROOT_DIR / "dist_backend"),
        "--workpath", str(ROOT_DIR / "build_backend"),
    ]

    # Code only: never --add-data / --add-binary anything data-bearing (*.db, .env, keys, backups, version
    # state, alembic.ini). The backend creates its database next to backend.exe on first run (plan section 0, R1/R4).
    # The one exception is the Alembic script folder (code): startup migrations load it from
    # sys._MEIPASS/alembic (database/migration_runner.py). Alembic imports mako at load time.
    cmd.extend(["--add-data", f"{ROOT_DIR / 'alembic'}{os.pathsep}alembic"])
    cmd.extend(["--collect-submodules", "alembic"])
    cmd.extend(["--collect-submodules", "mako"])

    # Second exception: OCR models (code-owned, read-only). RapidOCR models + config.yaml, onnxruntime native
    # libraries, and the Arabic recognizer folder (rec.onnx + dict.txt only).
    cmd.extend(["--collect-submodules", "rapidocr_onnxruntime"])
    cmd.extend(["--collect-data", "rapidocr_onnxruntime"])
    cmd.extend(["--collect-binaries", "onnxruntime"])
    arabic_models_dir = ROOT_DIR.joinpath(*ARABIC_OCR_MODELS_SUBDIR.split("/"))
    for filename in ARABIC_OCR_MODEL_FILES:
        cmd.extend(["--add-data", f"{arabic_models_dir / filename}{os.pathsep}{ARABIC_OCR_MODELS_SUBDIR}"])

    # Read-only runtime assets (CargoX invoice template & cities cache, Incoterms master matrix).
    for rel_src, bundle_dest in RUNTIME_BUNDLE_ASSETS:
        src_path = ROOT_DIR.joinpath(*rel_src.split("/"))
        cmd.extend(["--add-data", f"{src_path}{os.pathsep}{bundle_dest}"])

    # Add hidden imports
    for imp in hidden_imports:
        cmd.extend(["--hidden-import", imp])

    # Add app entrypoint
    cmd.append(str(ROOT_DIR / "backend_runner.py"))
    return cmd


def missing_ocr_bundle_inputs() -> List[str]:
    """What the OCR bundle needs but this build environment lacks (empty list = ready to build).

    A backend.exe built without these silently loses image / scanned-PDF OCR on client machines, so the build
    refuses to run instead (release gate)."""
    missing = [f"python package '{name}'" for name in OCR_PACKAGES if importlib.util.find_spec(name) is None]
    arabic_models_dir = ROOT_DIR.joinpath(*ARABIC_OCR_MODELS_SUBDIR.split("/"))
    missing.extend(
        f"model file {ARABIC_OCR_MODELS_SUBDIR}/{filename}"
        for filename in ARABIC_OCR_MODEL_FILES
        if not (arabic_models_dir / filename).is_file()
    )
    return missing


def missing_runtime_asset_inputs() -> List[str]:
    """Read-only runtime assets required inside backend.exe (empty list = ready to build)."""
    return [
        f"runtime asset {rel_src}"
        for rel_src, _ in RUNTIME_BUNDLE_ASSETS
        if not ROOT_DIR.joinpath(*rel_src.split("/")).is_file()
    ]


def build_backend():
    print("===============================================================================")
    print("        Sorour Logistics ERP - Compiling Standalone Backend Executable         ")
    print("===============================================================================")

    missing = missing_ocr_bundle_inputs()
    if missing:
        print("[ERROR] OCR bundle inputs are missing (pip install -r requirements.txt on Python 3.12):")
        for item in missing:
            print(f"        - {item}")
        return False

    missing_assets = missing_runtime_asset_inputs()
    if missing_assets:
        print("[ERROR] Required runtime assets are missing:")
        for item in missing_assets:
            print(f"        - {item}")
        return False

    cmd = build_pyinstaller_command()

    print("Running PyInstaller command...")
    result = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if result.returncode != 0:
        print(f"[ERROR] PyInstaller build failed with return code {result.returncode}")
        return False

    print("===============================================================================")
    print(f"[SUCCESS] Standalone backend.exe successfully created at: {ROOT_DIR / 'dist_backend' / 'backend.exe'}")
    print("===============================================================================")
    return True

if __name__ == "__main__":
    success = build_backend()
    sys.exit(0 if success else 1)
