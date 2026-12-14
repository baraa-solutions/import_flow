"""DEPRECATED: Legacy clean production packaging script.

Use ``package_production.py`` together with ``installer/importflow_setup.iss`` and
``scripts/release/bundle_guard.py`` instead. This script must never ship any
SQLite database (``*.db``, ``*.db-wal``, ``*.db-shm``, ``*.sqlite*``) and fails
closed whenever any database file is detected.
"""
import os
import sys
import shutil
import zipfile
import hashlib
import json
import warnings
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

DEPRECATED = True
DEPRECATION_MESSAGE = (
    "scripts/package_clean_production_build.py is DEPRECATED. "
    "Use package_production.py + installer/importflow_setup.iss instead."
)

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
STANDALONE = DIST / "Sorour_Logistics_Standalone"
DESKTOP = DIST / "Sorour_Logistics_Desktop"
WEB = DIST / "Sorour_Logistics_Web"
RELEASES = DIST / "releases"

FRONTEND_RELEASE = ROOT / "frontend" / "build" / "windows" / "x64" / "runner" / "Release"
FRONTEND_WEB = ROOT / "frontend" / "build" / "web"
BACKEND_EXE = ROOT / "dist_backend" / "backend.exe"
DB_SRC = ROOT / "sorour_logistics.db"

FORBIDDEN_DB_GLOBS = ("*.db", "*.db-wal", "*.db-shm", "*.db-journal", "*.sqlite*")


def find_forbidden_db_files() -> list[Path]:
    """Return any forbidden SQLite files present in source or dist directories."""
    found: list[Path] = []
    seen: set[Path] = set()

    def _record(path: Path) -> None:
        resolved = path.resolve()
        if resolved not in seen and path.is_file():
            seen.add(resolved)
            found.append(path)

    if DB_SRC.exists():
        _record(DB_SRC)

    for search_dir, recursive in ((ROOT, False), (ROOT / "data", True), (DIST, True)):
        if not search_dir.exists():
            continue
        for pattern in FORBIDDEN_DB_GLOBS:
            iterator = search_dir.rglob(pattern) if recursive else search_dir.glob(pattern)
            for match in iterator:
                _record(match)
    return found


def fail_if_db_present() -> None:
    """Fail closed when any *.db / *.sqlite* file is detected."""
    forbidden = find_forbidden_db_files()
    if forbidden:
        listed = ", ".join(str(p) for p in forbidden)
        raise RuntimeError(
            f"[REFUSED] Deprecated packaging script found forbidden database file(s): {listed}"
        )


def main():
    warnings.warn(DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2)
    print("=" * 80)
    print(f"[DEPRECATED] {DEPRECATION_MESSAGE}")
    print("      Assembling Clean Production Build for Sorour Logistics ERP")
    print("=" * 80)

    try:
        fail_if_db_present()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    # 1. Verify source artifacts (databases are never bundled)
    assert FRONTEND_RELEASE.exists(), f"Frontend release not found at {FRONTEND_RELEASE}"
    assert (FRONTEND_RELEASE / "frontend.exe").exists(), "frontend.exe missing"
    assert BACKEND_EXE.exists(), f"backend.exe not found at {BACKEND_EXE}"

    print("[1/5] Verified source binaries:")
    print(f"      - Frontend: {FRONTEND_RELEASE / 'frontend.exe'} ({FRONTEND_RELEASE.joinpath('frontend.exe').stat().st_size} bytes)")
    print(f"      - Backend:  {BACKEND_EXE} ({BACKEND_EXE.stat().st_size} bytes)")

    # 2. Package Desktop Client
    print("\n[2/5] Packaging Desktop Client (dist/Sorour_Logistics_Desktop)...")
    DESKTOP.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FRONTEND_RELEASE, DESKTOP, dirs_exist_ok=True)
    print(f"      Desktop package prepared at: {DESKTOP}")

    # 3. Package Standalone All-In-One Client
    print("\n[3/5] Packaging Standalone All-In-One (dist/Sorour_Logistics_Standalone)...")
    STANDALONE.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FRONTEND_RELEASE, STANDALONE, dirs_exist_ok=True)
    shutil.copy2(BACKEND_EXE, STANDALONE / "backend.exe")

    if (ROOT / "installer" / "app_icon.ico").exists():
        shutil.copy2(ROOT / "installer" / "app_icon.ico", STANDALONE / "app_icon.ico")

    # Create Silent VBS launcher
    vbs_content = '''Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strPath = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strPath

' 1. Free Port 28080 silently
WshShell.Run "cmd /c for /f ""tokens=5"" %p in ('netstat -ano ^| findstr "":28080""') do taskkill /f /pid %p", 0, True

' 2. Start Embedded Backend Server invisibly in background (0 = hidden)
If fso.FileExists(strPath & "\\backend.exe") Then
    WshShell.Run Chr(34) & strPath & "\\backend.exe" & Chr(34), 0, False
End If

' 3. Wait 1.5s for backend server ready
WScript.Sleep 1500

' 4. Start Native Windows Desktop App and WAIT until closed
If fso.FileExists(strPath & "\\frontend.exe") Then
    WshShell.Run Chr(34) & strPath & "\\frontend.exe" & Chr(34), 1, True
End If

' 5. When frontend is closed, terminate backend cleanly
WshShell.Run "taskkill /f /im backend.exe", 0, True
'''
    with open(STANDALONE / "Launch_Sorour_Logistics.vbs", "w", encoding="utf-8") as f:
        f.write(vbs_content)

    bat_content = '''@echo off
title Sorour Logistics ERP Production
setlocal

:: 1. Free Port 28080 if occupied
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":28080"') do taskkill /f /pid %%p >nul 2>&1

:: 2. Start Embedded Backend Engine (Silent Mode)
if exist "%~dp0backend.exe" (
    start "" "%~dp0backend.exe"
)

:: 3. Wait for API Server
ping 127.0.0.1 -n 2 >nul 2>&1

:: 4. Launch Desktop Client (.EXE)
start "" "%~dp0frontend.exe"
exit /b 0
'''
    with open(STANDALONE / "Sorour_Logistics_App.bat", "w", encoding="utf-8") as f:
        f.write(bat_content)

    print(f"      Standalone package prepared at: {STANDALONE}")

    # 4. Package Web Release
    print("\n[4/5] Packaging Web Release (dist/Sorour_Logistics_Web)...")
    if FRONTEND_WEB.exists():
        WEB.mkdir(parents=True, exist_ok=True)
        shutil.copytree(FRONTEND_WEB, WEB, dirs_exist_ok=True)
        print(f"      Web release prepared at: {WEB}")

    # 5. Create Root Production Launcher
    root_launcher_content = '''@echo off
title Sorour Logistics ERP Production
setlocal

echo ===============================================================================
echo             Sorour Logistics ERP - Production Standalone Launcher
echo ===============================================================================
echo.

if exist "%~dp0Sorour_Logistics_Standalone\\Launch_Sorour_Logistics.vbs" (
    start "" "%~dp0Sorour_Logistics_Standalone\\Launch_Sorour_Logistics.vbs"
    echo Application launched silently!
    exit /b 0
)

if exist "%~dp0Sorour_Logistics_Standalone\\Sorour_Logistics_App.bat" (
    start "" "%~dp0Sorour_Logistics_Standalone\\Sorour_Logistics_App.bat"
    exit /b 0
)

echo [ERROR] Sorour_Logistics_Standalone directory or launcher not found!
pause
exit /b 1
'''
    with open(DIST / "Start_Sorour_Logistics_Production.bat", "w", encoding="utf-8") as f:
        f.write(root_launcher_content)

    # 6. Create Compressed Portable ZIP package
    print("\n[5/5] Creating Portable ZIP archive in dist/releases/...")
    RELEASES.mkdir(parents=True, exist_ok=True)
    zip_name = "Sorour_Logistics_Clean_Production_Portable.zip"
    zip_path = RELEASES / zip_name

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fpath in STANDALONE.rglob("*"):
            if fpath.is_file():
                arcname = fpath.relative_to(STANDALONE.parent)
                zf.write(fpath, arcname)

    zip_size_mb = round(zip_path.stat().st_size / (1024 * 1024), 2)
    print(f"      Created ZIP: {zip_path} ({zip_size_mb} MB)")

    # 7. Final verification: fail closed if any database leaked into dist/
    try:
        fail_if_db_present()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    print("=" * 80)
    print("  [DEPRECATED] Packaging completed without database files.")
    print("=" * 80)

if __name__ == "__main__":
    main()
