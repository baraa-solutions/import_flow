import hashlib
import json
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(r"F:\Sorour_Logistics")
DIST = ROOT / "dist"
STANDALONE = DIST / "Sorour_Logistics_Standalone"
RELEASES = DIST / "releases"
SETUP_EXE = RELEASES / "Sorour_Logistics_Setup_v2.5.4.exe"
PORTABLE_ZIP = RELEASES / "Sorour_Logistics_v2.5.4_Windows_Portable.zip"

def calculate_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

print("Updating Portable ZIP for v2.5.4...")
with zipfile.ZipFile(PORTABLE_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for f in STANDALONE.rglob("*"):
        if f.is_file():
            arcname = f.relative_to(STANDALONE.parent)
            zf.write(f, arcname)

setup_size = round(SETUP_EXE.stat().st_size / (1024 * 1024), 2)
zip_size = round(PORTABLE_ZIP.stat().st_size / (1024 * 1024), 2)

print(f"Calculating SHA256 for Setup EXE ({setup_size} MB)...")
setup_hash = calculate_sha256(SETUP_EXE)

print(f"Calculating SHA256 for Portable ZIP ({zip_size} MB)...")
zip_hash = calculate_sha256(PORTABLE_ZIP)

manifest = {
    "version": "2.5.4",
    "build_number": 216,
    "release_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "app_name": "Sorour Logistics ERP",
    "packages": {
        "setup_exe": {
            "filename": "Sorour_Logistics_Setup_v2.5.4.exe",
            "size_mb": setup_size,
            "sha256": setup_hash,
            "path": str(SETUP_EXE)
        },
        "portable_zip": {
            "filename": "Sorour_Logistics_v2.5.4_Windows_Portable.zip",
            "size_mb": zip_size,
            "sha256": zip_hash,
            "path": str(PORTABLE_ZIP)
        },
        "standalone_folder": {
            "path": str(STANDALONE),
            "launcher": str(STANDALONE / "Launch_Sorour_Logistics.vbs")
        }
    }
}

manifest_path = RELEASES / "latest_release.json"
with open(manifest_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)

print("Updated latest_release.json successfully!")
print(f"Setup EXE:     {SETUP_EXE} ({setup_size} MB)")
print(f"Setup SHA256:  {setup_hash}")
print(f"Portable ZIP:  {PORTABLE_ZIP} ({zip_size} MB)")
print(f"Portable SHA:  {zip_hash}")
